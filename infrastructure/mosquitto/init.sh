#!/bin/sh
set -eu
umask 077
file=/mosquitto/auth/passwd.tmp
rm -f "$file"
mosquitto_passwd -b -c "$file" iot-agent "$MQTT_IOTA_PASSWORD"
mosquitto_passwd -b "$file" esp32 "$MQTT_ESP32_PASSWORD"
mosquitto_passwd -b "$file" robot "$MQTT_ROBOT_PASSWORD"
mosquitto_passwd -b "$file" rules "$MQTT_RULES_PASSWORD"
mosquitto_passwd -b "$file" gateway "$MQTT_GATEWAY_PASSWORD"
mosquitto_passwd -b "$file" doctor "$MQTT_DOCTOR_PASSWORD"
chown mosquitto:mosquitto "$file"
chmod 600 "$file"
mv -f "$file" /mosquitto/auth/passwd
echo 'MQTT credentials initialized'
