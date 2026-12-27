#!/command/with-contenv bashio

export BRMESH_ADAPTER_INDEX="$(bashio::config 'adapter_index')"
export BRMESH_ADVERTISE_SECONDS="$(bashio::config 'advertise_seconds')"

# Migrate installations that still have the old mesh_key option. New
# installations omit this option and generate a random key on first start.
if bashio::config.has_value 'mesh_key'; then
    export BRMESH_LEGACY_MESH_KEY="$(bashio::config 'mesh_key')"
fi
export BRMESH_API_PORT="$(bashio::config 'api_port')"
export BRMESH_API_TOKEN="$(bashio::config 'api_token')"

bashio::log.info "Starting BRMesh controller using raw HCI on hci${BRMESH_ADAPTER_INDEX}"
exec /opt/brmesh-venv/bin/python3 /app/app.py
