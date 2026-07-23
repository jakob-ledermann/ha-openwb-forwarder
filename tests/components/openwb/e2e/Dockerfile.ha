FROM ghcr.io/home-assistant/home-assistant:stable

COPY tests/components/openwb/e2e/ha-config /config
RUN rm -rf /config/.storage /config/.cache /config/.HA_VERSION /config/.ha_run.lock
COPY homeassistant/components/openwb /config/custom_components/openwb
RUN python3 -c "import json; p='/config/custom_components/openwb/manifest.json'; d=json.load(open(p)); d['version']='0.0.1'; json.dump(d,open(p,'w'),indent=2); print('patched manifest.json')"
