"""Voice ordering, kept apart so it can be taken out again.

To switch it off: untick Enabled in OMS Voice Settings.
To remove it: delete sales_oms/voice, realtime, frontend/src/voice, frontend/public/shruti-1, the doctype oms_voice_settings, the lines
marked "voice" in frontend/src/OrderScreen.vue and socket.io-client in frontend/package.json, then migrate."""
