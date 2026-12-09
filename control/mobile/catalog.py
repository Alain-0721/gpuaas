"""Model choices and conservative single-GPU memory budgets, in GiB."""
GPUS = ("T4", "L4", "A100", "A100-80", "H100", "G4")
DEFAULT = "huihui_ai/Qwen3.8-abliterated"
SMALL = "huihui_ai/qwen3.5-abliterated:9b"
CACHED = "huihui_ai/Qwen3.8-abliterated:27b-q5_K_L"
# Minimum usable runtime memory used for admission, not a hardware guarantee.
COLAB = {
    DEFAULT: 20, SMALL: 12, "huihui_ai/gemma-4-abliterated:26b":20,
    "hf.co/DavidAU/Qwen3.6-27B-Fable-Fusion-711-Uncensored-Heretic-NM-DAU-NEO-MAX-MTP-GGUF:Q4_K_M":20,
    "huihui_ai/qwen3.5-abliterated:27b":22, CACHED:32,
    "huihui_ai/gemma-4-abliterated:31b":32,
    "hf.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF:Q8_0":35,
    "huihui_ai/qwen3.5-abliterated:35b":36,
    "hf.co/huihui-ai/Huihui-Qwen3.5-122B-A10B-abliterated-GGUF:Q3_K_M":70,
    "hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:IQ4_XS":72,
    "huihui_ai/qwen3.5-abliterated:122b":88,
    "hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:Q4_K_M":84,
}
AMD = {
    CACHED: (32, None),
    "Qwen3.8-27B Q8_0": (38,"AMD_Radeon_Cloud_Qwen3.8-27B_Q8_0.ipynb"),
    "Qwen3.8-27B Q8_0_L": (38,"AMD_Radeon_Cloud_Qwen3.8-27B_Q8_0_L.ipynb"),
    "Qwen4-35B-A3B Q4_K_M": (30,"AMD_Radeon_Cloud_Qwen4-35B-A3B_Q4_K_M.ipynb"),
}

def choices(provider, hw):
    # Only residency owned by the local inference engine may be reclaimed.
    total = hw['total']
    capacity = min(total, hw['free'] + hw.get('reclaimable', 0))
    models = COLAB if provider=='colab' else {k:v[0] for k,v in AMD.items()}
    return [{'id':k,'minimum':v,'fits':capacity >= v} for k,v in models.items()]

def recommended(provider, hw):
    options = {i['id'] for i in choices(provider,hw) if i['fits']}
    if provider=='amd':
        order = [CACHED, "Qwen3.8-27B Q8_0", "Qwen4-35B-A3B Q4_K_M"] if CACHED in hw.get('cached',[]) else ["Qwen3.8-27B Q8_0", "Qwen4-35B-A3B Q4_K_M"]
    else:
        order = ["huihui_ai/qwen3.5-abliterated:35b",CACHED,DEFAULT,SMALL] if hw['total']>=70 else [CACHED,DEFAULT,SMALL]
    return next((x for x in order if x in options),None)
