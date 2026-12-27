#!/command/with-contenv bashio

export BRMESH_ADAPTER_INDEX="$(bashio::config 'adapter_index')"
export BRMESH_ADVERTISE_SECONDS="$(bashio::config 'advertise_seconds')"
export BRMESH_API_PORT="$(bashio::config 'api_port')"
export BRMESH_API_TOKEN="$(bashio::config 'api_token')"

bashio::log.info "Starting BRMesh controller using raw HCI on hci${BRMESH_ADAPTER_INDEX}"
exec /opt/brmesh-venv/bin/python3 /app/app.py
