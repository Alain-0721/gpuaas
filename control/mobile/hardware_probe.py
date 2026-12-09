"""Read-only runtime probe. Executed on the accepted provider, before any downloads."""
import json
import shutil
import subprocess
from pathlib import Path
import urllib.request

def local_json(path):
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:11434'+path,timeout=2) as r:
            return json.load(r)
    except (OSError,ValueError):
        return {}

def probe():
    architecture=''
    if shutil.which('nvidia-smi'):
        line=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.free',
                                     '--format=csv,noheader,nounits'],text=True,timeout=10).splitlines()[0]
        name,total,free=[x.strip() for x in line.split(',')]
        total,free=float(total)/1024,float(free)/1024
    else:
        import torch
        if not torch.version.hip or not torch.cuda.is_available():
            raise RuntimeError("运行时没有可用的 NVIDIA 或 AMD GPU")
        name=torch.cuda.get_device_name(0)
        architecture=str(getattr(torch.cuda.get_device_properties(0),'gcnArchName','')).split(':')[0]
        free,total=[v/2**30 for v in torch.cuda.mem_get_info(0)]
    loaded=local_json('/api/ps').get('models',[])
    cached=[m['name'] for m in local_json('/api/tags').get('models',[])]
    manifest=Path('/workspace/dsh_amd_workspace/ollama_models/manifests/registry.ollama.ai')
    if manifest.is_dir():
        for f in manifest.glob('*/*/*'):
            if f.is_file():
                owner,model,tag=f.relative_to(manifest).parts
                cached.append(f'{owner}/{model}:{tag}')
    print('GPUAAS_HW='+json.dumps(dict(name=name,architecture=architecture,total=round(total,2),free=round(free,2),
          reclaimable=round(sum(m.get('size_vram',0) for m in loaded)/2**30,2),cached=sorted(set(cached)))))

probe()
