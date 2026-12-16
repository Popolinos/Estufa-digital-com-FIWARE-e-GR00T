extends Node
## Desktop-only operator transport. No MQTT credentials are exposed to Godot.
signal event_received(topic: String, data: Dictionary)
signal status_received(data: Dictionary)
signal feedback(data: Dictionary)
signal connection_changed(connected: bool)
var base = "http://127.0.0.1:8765"
var token = ""
var socket = WebSocketPeer.new()
var configured = false
var connected = false
var retry = 0.0
var heartbeat = 0.0
var lease_s = 5.0
var reconnect_s = 2.0
var max_scene_bytes = 67108864

func _ready():
	var port = OS.get_environment("ESTUFA_GATEWAY_PORT")
	if not port.is_empty():
		base = "http://127.0.0.1:" + port
	token = OS.get_environment("ESTUFA_UI_TOKEN")

func request(path: String, callback: Callable, method = HTTPClient.METHOD_GET, payload = {}, limit = 2097152):
	var req = HTTPRequest.new()
	add_child(req)
	req.timeout = 30.0
	req.body_size_limit = limit
	req.request_completed.connect(func(result, code, _headers, body):
		callback.call(result == HTTPRequest.RESULT_SUCCESS and code >= 200 and code < 300, body, code)
		req.queue_free()
	)
	var err = req.request(base + path, PackedStringArray(["Authorization: Bearer " + token, "Content-Type: application/json"]), method, "" if method == HTTPClient.METHOD_GET else JSON.stringify(payload))
	if err != OK:
		req.queue_free()
		callback.call(false, PackedByteArray(), 0)

func start(cfg: Dictionary):
	lease_s = float(cfg.missions.operator_lease_s)
	reconnect_s = float(cfg.gateway.reconnect_s)
	max_scene_bytes = int(cfg.gateway.max_scene_bytes)
	configured = true
	retry = 0.0

func _process(delta):
	if not configured:
		return
	socket.poll()
	var state = socket.get_ready_state()
	if state == WebSocketPeer.STATE_OPEN:
		if not connected:
			connected = true
			connection_changed.emit(true)
			heartbeat = 0.0
		heartbeat -= delta
		if heartbeat <= 0:
			socket.send_text('{"type":"heartbeat"}')
			heartbeat = lease_s / 3.0
		# A bounded drain leaves time for rendering; the gateway coalesces telemetry.
		for i in range(min(128, socket.get_available_packet_count())):
			var msg = JSON.parse_string(socket.get_packet().get_string_from_utf8())
			if not msg is Dictionary:
				continue
			match msg.get("type", ""):
				"event": event_received.emit(str(msg.topic), msg.data)
				"health": status_received.emit(msg)
				_: feedback.emit(msg)
	elif state == WebSocketPeer.STATE_CLOSED:
		if connected:
			connected = false
			connection_changed.emit(false)
		retry -= delta
		if retry <= 0:
			retry = reconnect_s
			socket = WebSocketPeer.new()
			socket.handshake_headers = PackedStringArray(["Authorization: Bearer " + token])
			socket.inbound_buffer_size = 1048576
			socket.connect_to_url(base.replace("http://", "ws://") + "/ws")

func uuid() -> String:
	var b = Crypto.new().generate_random_bytes(16)
	b[6] = (b[6] & 15) | 64
	b[8] = (b[8] & 63) | 128
	var s = b.hex_encode()
	return s.substr(0,8) + "-" + s.substr(8,4) + "-" + s.substr(12,4) + "-" + s.substr(16,4) + "-" + s.substr(20,12)

func command(op: String, params: Dictionary) -> String:
	if not connected:
		return ""
	var id = uuid()
	if socket.send_text(JSON.stringify({"type":"command", "command_id":id, "op":op, "params":params})) != OK:
		return ""
	return id
