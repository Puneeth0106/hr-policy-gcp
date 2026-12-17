import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hr_assistant import config, document_loader, processor
from hr_assistant.splitter import split_into_chunks


class CorpusBucket:
    def __init__(self, objects):
        self.objects = dict(objects)
        self.writes = []

    def list_blobs(self, *, prefix):
        return [self.blob(name) for name in sorted(self.objects) if name.startswith(prefix)]

    def blob(self, name):
        def upload(payload, *, content_type):
            self.writes.append((name, content_type))
            self.objects[name] = payload.encode()

        return SimpleNamespace(
            name=name,
            download_as_bytes=lambda: self.objects[name],
            download_as_text=lambda: self.objects[name].decode(),
            upload_from_string=upload,
        )


class DocumentProcessingTests(unittest.TestCase):
    def use_bucket(self, objects):
        bucket = CorpusBucket(objects)
        client = patch.object(processor.storage, 'Client', return_value=SimpleNamespace(
            bucket=lambda name: bucket,
        ))
        client.start()
        self.addCleanup(client.stop)
        return bucket

    def test_sample_corpus_round_trips_through_real_parsers_and_chunker(self):
        data = Path(__file__).resolve().parents[1] / 'data'
        policies = {config.GCS_PREFIX + path.name: path.read_bytes() for path in data.glob('*.txt')}
        noise = {config.NOISE_GCS_PREFIX + path.name: path.read_bytes() for path in (data / 'noise').iterdir()}
        bucket = self.use_bucket(policies | noise)
        self.assertEqual(processor.process_raw_to_json('demo'), 18)
        self.assertEqual(processor.process_raw_to_json('demo'), 18)
        self.assertEqual(len(bucket.objects), 36)
        documents = document_loader.load_processed_documents_from_gcs('demo')
        self.assertEqual(len(documents), 18)
        self.assertTrue(all(doc.page_content.strip() for doc in documents))
        chunks = split_into_chunks(documents)
        self.assertTrue(all(0 < len(chunk.page_content) <= config.CHUNK_SIZE for chunk in chunks))
        self.assertEqual({chunk.metadata['source'] for chunk in chunks},
                         {Path(name).name for name in policies | noise})
        self.assertEqual({doc.metadata['policy_category'] for doc in documents
                          if '/hr-policies/' in doc.metadata['gcs_path']}, config.HR_POLICY_CATEGORIES)

    def test_ignores_unsupported_objects_and_blank_text(self):
        bucket = self.use_bucket({
            config.GCS_PREFIX + 'notes.csv': b'x,y',
            config.GCS_PREFIX + 'old.pdf/': b'',
            config.GCS_PREFIX + 'blank.txt': b' \n\t',
            config.GCS_PREFIX + 'leave.TXT': b'Policy Category: Leave\nExample',
        })
        self.assertEqual(processor.process_raw_to_json('demo'), 1)
        self.assertEqual(bucket.writes, [(config.PROCESSED_HR_PREFIX + 'leave.json', 'application/json')])
        raw = document_loader.load_documents_from_gcs('demo')
        self.assertEqual([doc.metadata['source'] for doc in raw], ['leave.TXT'])

    def test_rejects_duplicate_output_before_uploading(self):
        bucket = self.use_bucket({
            config.GCS_PREFIX + 'record.txt': b'Policy Category: Leave',
            config.NOISE_GCS_PREFIX + 'one/report.txt': b'Category: Sales',
            config.NOISE_GCS_PREFIX + 'two/report.txt': b'Category: Business',
        })
        with self.assertRaisesRegex(ValueError, 'same processed object'):
            processor.process_raw_to_json('demo')
        self.assertEqual(bucket.writes, [])

    def test_reads_legacy_records_but_ignores_blank_ones(self):
        def record(text):
            return json.dumps({
                'text': text,
                'source': 'test.txt',
                'policy_category': 'Leave',
                'raw_gcs_path': 'gs://demo/raw/hr-policies/test.txt',
            }).encode()

        self.use_bucket({
            config.PROCESSED_HR_PREFIX + 'blank.json': record(' '),
            config.PROCESSED_HR_PREFIX + 'current.json': record('Current policy'),
        })
        self.assertEqual([doc.page_content for doc in document_loader.load_processed_documents_from_gcs('demo')],
                         ['Current policy'])
