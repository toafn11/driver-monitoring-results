import json,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
import numpy as np
from demo import ROOT,parse_args
from driver_system.int8 import ASSETS,BRANCHES,choose,load,use_int8

BUNDLE=ROOT/'models';INSTALLED=(BUNDLE/'int8').is_dir() and (BUNDLE/'manifest.json').is_file()


class Int8Tests(unittest.TestCase):
    def test_assets_belong_to_the_frozen_models(self):
        frozen=json.loads((ROOT/'config/final_lock.json').read_text())['policy']['models']
        for kind,entry in json.loads(ASSETS.read_text())['models'].items():
            self.assertEqual(entry['source_checkpoint_sha256'],frozen[kind]['sha256']);self.assertEqual(entry['classes'],frozen[kind]['classes'])
    def test_release_archive_lists_the_same_files(self):
        assets=json.loads(ASSETS.read_text())
        self.assertEqual(assets['release']['files'],{e['file']:e['sha256'] for e in assets['models'].values()})
    def test_unsupported_torch_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp,patch('driver_system.int8.supported',return_value=False):
            self.assertEqual(choose('auto','cpu',tmp),'float32')
            with self.assertRaises(ValueError):choose('int8','cpu',tmp)
    def test_precision_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(choose('auto','cpu',tmp),'int8');self.assertEqual(choose('auto','cuda',tmp),'float32')
            self.assertEqual(choose('auto','cpu',Path(tmp)/'none'),'float32');self.assertEqual(choose('float32','cpu',tmp),'float32')
            with self.assertRaises(ValueError):choose('int8','cuda',tmp)
        self.assertEqual(parse_args(['--camera','0']).precision,'auto')
    def test_missing_or_corrupt_files_are_rejected(self):
        manifest={'models':json.loads((ROOT/'config/final_lock.json').read_text())['policy']['models']}
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'Missing INT8'):load(tmp,manifest)
            for entry in json.loads(ASSETS.read_text())['models'].values():(Path(tmp)/entry['file']).write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):load(tmp,manifest)
    @unittest.skipUnless(INSTALLED,'INT8 models are not installed')
    def test_networks_are_replaced_and_outputs_stay_valid(self):
        from driver_system.runtime import DriverSystem
        system=DriverSystem(BUNDLE)
        try:
            old={a:getattr(system,a).model for a in BRANCHES.values()};use_int8(system,BUNDLE/'int8')
            self.assertTrue(all(getattr(system,a).model is not m for a,m in old.items()))
            predictions=[system.gaze.predict(np.zeros((224,448,3),np.uint8)),*system.drowsiness.predict(np.zeros((224,224,3),np.uint8)).values(),
                *system.action.predict(np.zeros((224,224,3),np.uint8)).values()]
            self.assertEqual(len(predictions),4)
            for p in predictions:self.assertAlmostEqual(sum(p['probabilities'].values()),1,places=4)
        finally:system.close()


if __name__=='__main__':unittest.main()
