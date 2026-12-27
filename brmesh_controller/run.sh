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

# Install the bundled native integration. HACS is not required. The app owns
# this domain directory so stale files from an older bundled version cannot
# remain after an update.
if [ -d /config ]; then
    mkdir -p /config/custom_components
    rm -rf /config/custom_components/brmesh
    cp -a /app/integration/brmesh /config/custom_components/brmesh
    bashio::log.info "Installed bundled BRMesh Home Assistant integration"
else
    bashio::log.error "Home Assistant config is not mounted; native integration was not installed"
fi

bashio::log.info "Starting BRMesh controller using raw HCI on hci${BRMESH_ADAPTER_INDEX}"
exec /opt/brmesh-venv/bin/python3 /app/app.py
