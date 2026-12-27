#!/command/with-contenv bashio

if ! bashio::config.has_value 'mesh_key'; then
    bashio::exit.nok "Set the light's eight-hex-digit mesh_key in the Configuration tab"
fi

export BRMESH_KEY="$(bashio::config 'mesh_key')"
export BRMESH_ADDRESS="$(bashio::config 'address')"
export BRMESH_DEVICE_NAME="$(bashio::config 'device_name')"
export BRMESH_ADAPTER_INDEX="$(bashio::config 'adapter_index')"
export BRMESH_RADIO_BACKEND="$(bashio::config 'radio_backend')"
export BRMESH_KEEP_MANUAL_LIGHT="$(bashio::config 'keep_manual_light')"
export BRMESH_AUTO_PAIR="$(bashio::config 'auto_pair')"
export BRMESH_ADVERTISE_SECONDS="$(bashio::config 'advertise_seconds')"
export BRMESH_API_PORT="$(bashio::config 'api_port')"
export BRMESH_API_TOKEN="$(bashio::config 'api_token')"

bashio::log.info "Starting BRMesh controller for address ${BRMESH_ADDRESS} using ${BRMESH_RADIO_BACKEND} on hci${BRMESH_ADAPTER_INDEX}"
exec /opt/brmesh-venv/bin/python3 /app/app.py
