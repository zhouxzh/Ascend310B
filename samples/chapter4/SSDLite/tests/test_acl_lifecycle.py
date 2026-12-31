import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssdlite320 import backends


class TestAclLifecycle(unittest.TestCase):
    def setUp(self):
        self.acl = Mock()
        self.acl.init.return_value = 0
        self.acl.rt.set_device.return_value = 0
        self.acl.rt.create_context.return_value = (10, 0)
        self.acl.rt.set_context.return_value = 0
        self.acl.rt.malloc.return_value = (20, 0)
        self.acl.mdl.load_from_file.side_effect = [(1, 0), (2, 0)]
        self.acl.mdl.get_desc.return_value = 0
        self.acl.mdl.get_num_inputs.return_value = 1
        self.acl.mdl.get_num_outputs.return_value = 2
        self.acl.mdl.get_input_size_by_index.return_value = 4
        self.acl.mdl.get_output_size_by_index.return_value = 4
        self.acl.mdl.add_dataset_buffer.return_value = 0
        self.acl.mdl.get_output_dims.return_value = ({"dimCount": 1, "dims": [1]}, 0)

    def test_consecutive_models_use_one_acl_initialization(self):
        with patch.object(backends, "acl", self.acl):
            with backends.AclSession(0) as session:
                for name in ("first.om", "second.om"):
                    backends.AclNpuRunner(name, session=session).release()
                    self.acl.finalize.assert_not_called()
                self.assertEqual(self.acl.mdl.unload.call_count, 2)
            self.acl.init.assert_called_once_with()
            self.acl.finalize.assert_called_once_with()

    def test_failed_model_does_not_release_the_borrowed_session(self):
        self.acl.mdl.add_dataset_buffer.side_effect = [1, 0, 0, 0]
        with patch.object(backends, "acl", self.acl):
            with backends.AclSession(0) as session:
                with self.assertRaisesRegex(RuntimeError, "add_dataset_buffer"):
                    backends.AclNpuRunner("broken.om", session=session)
                self.acl.rt.free.assert_called_once_with(20)
                self.acl.mdl.unload.assert_called_once_with(1)
                self.acl.finalize.assert_not_called()
                backends.AclNpuRunner("working.om", session=session).release()
            self.acl.finalize.assert_called_once_with()
