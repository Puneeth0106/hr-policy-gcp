"""Exercise the actual Streamlit script without external services."""

import unittest
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from hr_assistant import config, pipeline

APP = Path(__file__).resolve().parents[1] / "app.py"


class StreamlitStartupTests(unittest.TestCase):
    def setUp(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        self.app = AppTest.from_file(str(APP))
        self.app.secrets["auth"] = {}

    def test_missing_config_shows_setup_message_without_bootstrap(self):
        with (
            patch.object(config, "PROJECT_ID", None),
            patch.object(pipeline, "_bootstrap_collection") as bootstrap,
        ):
            self.app.run()

        self.assertFalse(self.app.exception)
        self.assertIn("PROJECT_ID", self.app.error[0].value)
        self.assertIn(".env.example", self.app.info[0].value)
        self.assertFalse(self.app.chat_input)
        bootstrap.assert_not_called()

    def test_chat_preserves_the_session_thread_across_reruns(self):
        agent, cache = object(), object()
        with (
            patch.object(pipeline, "build_hr_assistant", return_value=(agent, cache)) as build,
            patch.object(pipeline, "ask", return_value="Sample answer [leave_policy.txt]") as ask,
        ):
            self.app.run()
            self.assertFalse(self.app.exception)
            thread_id = self.app.session_state["thread_id"]
            self.app.chat_input[0].set_value("What is the leave policy?").run()
            self.app.run()

        self.assertFalse(self.app.exception)
        build.assert_called_once_with()
        ask.assert_called_once_with(agent, cache, "What is the leave policy?", thread_id=thread_id)
        self.assertEqual(self.app.session_state["thread_id"], thread_id)
        self.assertEqual(self.app.chat_message[1].markdown[0].value, "Sample answer [leave_policy.txt]")
