BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE gpu_devices (
    id SERIAL NOT NULL, 
    index INTEGER NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    uuid VARCHAR(80) NOT NULL, 
    memory_total_mb INTEGER NOT NULL, 
    driver VARCHAR(40) NOT NULL, 
    cuda VARCHAR(20) NOT NULL, 
    reserved_for VARCHAR(20) NOT NULL, 
    last_seen TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (index)
);

CREATE TABLE llm_models (
    id SERIAL NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    hf_repo VARCHAR(200) NOT NULL, 
    params_b FLOAT NOT NULL, 
    licence VARCHAR(100) NOT NULL, 
    quantization VARCHAR(20) NOT NULL, 
    engine VARCHAR(30) NOT NULL, 
    gpu_index INTEGER, 
    max_context INTEGER NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    base_model_id INTEGER, 
    adapter_path VARCHAR(500), 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(base_model_id) REFERENCES llm_models (id)
);

CREATE TABLE users (
    id SERIAL NOT NULL, 
    email VARCHAR(200) NOT NULL, 
    full_name VARCHAR(200) NOT NULL, 
    department VARCHAR(200) NOT NULL, 
    password_hash VARCHAR(200) NOT NULL, 
    role VARCHAR(40) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    gpu_quota_hours FLOAT NOT NULL, 
    gpu_hours_used FLOAT NOT NULL, 
    max_concurrent_jobs INTEGER NOT NULL, 
    storage_quota_mb INTEGER NOT NULL, 
    storage_used_mb FLOAT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_login_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE audit_logs (
    id BIGSERIAL NOT NULL, 
    user_id INTEGER, 
    action VARCHAR(80) NOT NULL, 
    target_type VARCHAR(40) NOT NULL, 
    target_id VARCHAR(40) NOT NULL, 
    detail JSON NOT NULL, 
    ip VARCHAR(64) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE gpu_allocations (
    id SERIAL NOT NULL, 
    gpu_index INTEGER NOT NULL, 
    user_id INTEGER NOT NULL, 
    job_kind VARCHAR(20) NOT NULL, 
    job_id INTEGER NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    ended_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE projects (
    id SERIAL NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    description TEXT NOT NULL, 
    owner_id INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(owner_id) REFERENCES users (id)
);

CREATE TABLE api_keys (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    project_id INTEGER, 
    name VARCHAR(100) NOT NULL, 
    prefix VARCHAR(12) NOT NULL, 
    key_hash VARCHAR(200) NOT NULL, 
    rate_limit_per_min INTEGER NOT NULL, 
    revoked BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_api_keys_prefix ON api_keys (prefix);

CREATE TABLE datasets (
    id SERIAL NOT NULL, 
    project_id INTEGER NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    task VARCHAR(40) NOT NULL, 
    kind VARCHAR(20) NOT NULL, 
    visibility VARCHAR(20) NOT NULL, 
    created_by INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(created_by) REFERENCES users (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE models (
    id SERIAL NOT NULL, 
    project_id INTEGER NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    task VARCHAR(40) NOT NULL, 
    architecture VARCHAR(60) NOT NULL, 
    owner_id INTEGER NOT NULL, 
    licence VARCHAR(100) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(owner_id) REFERENCES users (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE
);

CREATE TABLE project_members (
    id SERIAL NOT NULL, 
    project_id INTEGER NOT NULL, 
    user_id INTEGER NOT NULL, 
    access VARCHAR(20) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    UNIQUE (project_id, user_id)
);

CREATE TABLE dataset_versions (
    id SERIAL NOT NULL, 
    dataset_id INTEGER NOT NULL, 
    version INTEGER NOT NULL, 
    path VARCHAR(500) NOT NULL, 
    size_bytes BIGINT NOT NULL, 
    n_rows INTEGER NOT NULL, 
    target_column VARCHAR(200), 
    stats JSON NOT NULL, 
    split JSON NOT NULL, 
    note VARCHAR(300) NOT NULL, 
    parent_version INTEGER, 
    created_by INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(created_by) REFERENCES users (id), 
    FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    UNIQUE (dataset_id, version)
);

CREATE TABLE finetune_jobs (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    project_id INTEGER NOT NULL, 
    base_model_id INTEGER NOT NULL, 
    dataset_version_id INTEGER NOT NULL, 
    method VARCHAR(20) NOT NULL, 
    config JSON NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    metrics JSON NOT NULL, 
    output_model_id INTEGER, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(base_model_id) REFERENCES llm_models (id), 
    FOREIGN KEY(dataset_version_id) REFERENCES dataset_versions (id), 
    FOREIGN KEY(output_model_id) REFERENCES llm_models (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE training_jobs (
    id SERIAL NOT NULL, 
    project_id INTEGER NOT NULL, 
    dataset_version_id INTEGER NOT NULL, 
    user_id INTEGER NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    task VARCHAR(40) NOT NULL, 
    architecture VARCHAR(60) NOT NULL, 
    hyperparams JSON NOT NULL, 
    gpu_index INTEGER, 
    status VARCHAR(20) NOT NULL, 
    progress FLOAT NOT NULL, 
    message TEXT NOT NULL, 
    device VARCHAR(120) NOT NULL, 
    final_metrics JSON NOT NULL, 
    checkpoint_path VARCHAR(500), 
    mlflow_run_id VARCHAR(64), 
    cancel_requested BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE, 
    finished_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(dataset_version_id) REFERENCES dataset_versions (id), 
    FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE, 
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_training_jobs_status ON training_jobs (status);

CREATE TABLE job_metrics (
    id SERIAL NOT NULL, 
    job_id INTEGER NOT NULL, 
    epoch INTEGER NOT NULL, 
    train_loss FLOAT, 
    val_loss FLOAT, 
    accuracy FLOAT, 
    precision FLOAT, 
    recall FLOAT, 
    f1 FLOAT, 
    gpu_util FLOAT, 
    gpu_mem_mb FLOAT, 
    seconds FLOAT NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(job_id) REFERENCES training_jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_job_metrics_job_id ON job_metrics (job_id);

CREATE TABLE model_versions (
    id SERIAL NOT NULL, 
    model_id INTEGER NOT NULL, 
    version INTEGER NOT NULL, 
    training_job_id INTEGER, 
    framework_format VARCHAR(20) NOT NULL, 
    path VARCHAR(500) NOT NULL, 
    size_bytes BIGINT NOT NULL, 
    metrics JSON NOT NULL, 
    io_spec JSON NOT NULL, 
    stage VARCHAR(20) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(model_id) REFERENCES models (id) ON DELETE CASCADE, 
    FOREIGN KEY(training_job_id) REFERENCES training_jobs (id) ON DELETE SET NULL, 
    UNIQUE (model_id, version)
);

CREATE TABLE deployments (
    id SERIAL NOT NULL, 
    model_version_id INTEGER NOT NULL, 
    triton_name VARCHAR(120) NOT NULL, 
    backend VARCHAR(30) NOT NULL, 
    config JSON NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    created_by INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(created_by) REFERENCES users (id), 
    FOREIGN KEY(model_version_id) REFERENCES model_versions (id) ON DELETE CASCADE, 
    UNIQUE (triton_name)
);

CREATE TABLE onnx_exports (
    id SERIAL NOT NULL, 
    model_version_id INTEGER NOT NULL, 
    opset INTEGER NOT NULL, 
    dynamic_batch BOOLEAN NOT NULL, 
    input_shape JSON NOT NULL, 
    path VARCHAR(500) NOT NULL, 
    valid BOOLEAN NOT NULL, 
    max_abs_diff FLOAT, 
    log TEXT NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(model_version_id) REFERENCES model_versions (id) ON DELETE CASCADE
);

CREATE TABLE inference_logs (
    id BIGSERIAL NOT NULL, 
    deployment_id INTEGER, 
    llm_model_id INTEGER, 
    user_id INTEGER, 
    latency_ms FLOAT NOT NULL, 
    tokens_in INTEGER NOT NULL, 
    tokens_out INTEGER NOT NULL, 
    ok BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(deployment_id) REFERENCES deployments (id) ON DELETE SET NULL, 
    FOREIGN KEY(llm_model_id) REFERENCES llm_models (id) ON DELETE SET NULL, 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_inference_logs_created_at ON inference_logs (created_at);

CREATE TABLE tensorrt_engines (
    id SERIAL NOT NULL, 
    onnx_export_id INTEGER NOT NULL, 
    precision VARCHAR(10) NOT NULL, 
    profile JSON NOT NULL, 
    gpu_name VARCHAR(120) NOT NULL, 
    trt_version VARCHAR(40) NOT NULL, 
    path VARCHAR(500) NOT NULL, 
    benchmark JSON NOT NULL, 
    log TEXT NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(onnx_export_id) REFERENCES onnx_exports (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

COMMIT;

