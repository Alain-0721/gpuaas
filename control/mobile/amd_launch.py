"""Executed inside the AMD kernel after loading the selected notebook's definitions."""
def launch_selected(selection, use_cached):
    global WORK_DIR, MODEL_DIR, BRIDGE_DIR, KEY_PATH, OLLAMA_DIR, OLLAMA_BIN
    persistent = Path('/workspace/dsh_amd_workspace')
    # Reuse the tested system-disk runtime when the persistent volume only holds weights.
    WORK_DIR = Path('/opt/gpuaas-amd-test')
    WORK_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    MODEL_DIR = persistent/'ollama_models'
    BRIDGE_DIR = persistent/'bridge'
    KEY_PATH = BRIDGE_DIR/'secret.key'
    OLLAMA_DIR = WORK_DIR/f'ollama-v{OLLAMA_VERSION}'
    OLLAMA_BIN = OLLAMA_DIR/'bin/ollama'
    blob_dir=MODEL_DIR/'blobs'
    blob_dir.mkdir(parents=True,exist_ok=True)
    with deployment_lock():
        check_environment()
        existing = optional_local_status(UPSTREAM,'/api/version')
        path=dependency_path()
        if existing is None:
            install_ollama(path)
        env=environment(path)
        status=existing or launch_service('ollama',[str(OLLAMA_BIN),'serve'],env,UPSTREAM,'/api/version')
        require_ollama_version(status)
        if use_cached:
            name=selection
            if not any(m['name']==name for m in local_json(UPSTREAM,'/api/tags')['models']):
                raise RuntimeError('本实例没有该缓存模型')
        else:
            profile=choose_model_source()
            for asset in profile['assets']:
                dest=model_blob(asset)
                if dest.is_file() or shutil.disk_usage(blob_dir).free >= asset['size']+2*GIB:
                    target=dest
                else:
                    target=WORK_DIR/'model-blobs'/dest.name
                    if not target.exists() and shutil.disk_usage(WORK_DIR).free < asset['size']+2*GIB:
                        raise RuntimeError('实例磁盘空间不足')
                checked_download(target,asset,chunk_size=128*MIB)
                if target!=dest:
                    if dest.is_symlink() and dest.readlink()==target:
                        pass
                    elif not dest.exists() and not dest.is_symlink():
                        dest.symlink_to(target)
                    else:
                        raise RuntimeError('模型缓存位置已被占用')
            name=register_model(profile)
        warm=local_json(UPSTREAM,'/api/generate',{'model':name,'prompt':'Say ready.','stream':False,'think':False,
                        'keep_alive':KEEP_ALIVE,'options':{'num_predict':24}},timeout=900)
        if not warm.get('done'):raise RuntimeError('模型预热失败')
        key=load_key()
        ensure_gateway(env,key)
        context=show_residency(name)
        verify_gateway(name,key)
        public=public_tunnel_url()
        metadata={'platform':'amd-radeon-cloud','model':name,'context_length':context,'upstream_model':UPSTREAM_MODEL}
        publish_aliyun(public,metadata)
        print('GPUAAS_MODEL='+json.dumps(name),flush=True)
