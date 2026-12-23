#!/usr/bin/env bash
# PulseAudio virtual speaker (hear CEO) + virtual mic (agents speak).
set -x
pulseaudio --start --exit-idle-time=-1 || true
pactl load-module module-null-sink sink_name=office_speaker sink_properties=device.description=OfficeSpeaker || true
pactl load-module module-null-sink sink_name=office_mic_sink sink_properties=device.description=OfficeMicSink || true
pactl load-module module-remap-source master=office_mic_sink.monitor source_name=office_mic source_properties=device.description=OfficeMic || true
pactl set-default-source office_mic || true
pactl set-default-sink office_speaker || true
pactl list short sources; pactl list short sinks
