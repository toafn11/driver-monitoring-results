"""Optional INT8 networks for CPU. Preprocessing, class order and alert policy are unchanged."""
import hashlib
import json
from pathlib import Path
import torch
from torch import nn

ASSETS=Path(__file__).resolve().parents[1]/'config/int8_assets.json'
BRANCHES={'gaze':'gaze','drowsiness':'drowsiness','distraction':'action'}


class GazeLogits(nn.Module):
    """The exported network returns a dict of heads; GazePredictor expects the gaze logits."""
    def __init__(self,model):super().__init__();self.model=model
    def forward(self,x):return self.model(x)['gaze']


def supported():return 'onednn' in torch.backends.quantized.supported_engines


def choose(precision,device,folder):
    """Resolve 'auto': INT8 on CPU when it is installed and supported, otherwise the original float32 models."""
    if precision=='int8' and device!='cpu':raise ValueError('INT8 models run on CPU only. Use --device cpu or --precision float32.')
    if precision=='int8' and not supported():raise ValueError('This PyTorch build cannot run the INT8 models. Use --precision float32.')
    if precision=='auto':return 'int8' if device=='cpu' and supported() and Path(folder).is_dir() else 'float32'
    return precision


def load(folder,manifest):
    """Check every file against the committed SHA256 before loading any of them."""
    entries=json.loads(ASSETS.read_text())['models'];folder=Path(folder)
    for kind in BRANCHES:
        entry=entries[kind];path=folder/entry['file'];original=manifest['models'][kind]
        if not path.is_file():raise ValueError(f'Missing INT8 model {path}. Install all three files or use --precision float32.')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('INT8 hash mismatch: '+entry['file'])
        if entry['source_checkpoint_sha256']!=original['sha256'] or entry['classes']!=original['classes']:
            raise ValueError('INT8 model does not belong to this bundle: '+entry['file'])
    return {kind:torch.jit.load(str(folder/entries[kind]['file']),map_location='cpu').eval() for kind in BRANCHES}


def use_int8(system,folder):
    """Replace the three networks of a loaded DriverSystem."""
    models=load(folder,system.manifest)
    for kind,attribute in BRANCHES.items():
        getattr(system,attribute).model=GazeLogits(models[kind]) if kind=='gaze' else models[kind]
