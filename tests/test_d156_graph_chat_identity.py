import types
import unittest
from operator_dashboard import _graph_refresh_targets


class D156GraphChatIdentityTests(unittest.TestCase):
    def test_identical_message_ids_from_two_chats_are_not_cross_routed(self):
        app=types.SimpleNamespace(
            user_graph_dashboard={1:77,2:77},
            user_graph_chat={1:10,2:20},
            chat_graph_dashboard={10:77,20:77},
        )
        self.assertEqual(list(_graph_refresh_targets(app)),[(10,1),(20,2)])

    def test_no_known_user_chat_binding_does_not_guess_by_message_id(self):
        app=types.SimpleNamespace(
            user_graph_dashboard={1:77},
            user_graph_chat={},
            chat_graph_dashboard={10:77},
        )
        self.assertEqual(list(_graph_refresh_targets(app)),[])

    def test_stale_chat_mapping_is_skipped(self):
        app=types.SimpleNamespace(
            user_graph_dashboard={1:77,2:101},
            user_graph_chat={1:10,2:20},
            chat_graph_dashboard={10:88,20:101},
        )
        self.assertEqual(list(_graph_refresh_targets(app)),[(20,2)])


if __name__=="__main__":
    unittest.main()
