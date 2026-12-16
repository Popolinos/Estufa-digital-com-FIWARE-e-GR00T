extends Node3D
## Pure visual mirror. Physics and selection addresses come from the simulator.
signal selected(table: int, row: int)
var camera = Camera3D.new()
var sun = DirectionalLight3D.new()
var scene_root: Node3D
var nodes = {}
var targets = {}
var markers = {}
var desired = {}
var alert_tables = {}
var zone_valves = {}
var fan_on = false
var shade_on = false
var focus = Vector3(0,0.8,0)
var focus_goal = focus
var distance = 16.0
var distance_goal = 16.0
var yaw = 0.75
var pitch = 0.72
var follow = false
var robot_focus = Vector3.ZERO
var selected_key = ""
var marker_root = Node3D.new()
var effects_root = Node3D.new()
var effects = []
var shade_mesh: MeshInstance3D
var viewport_container: SubViewportContainer
var press_pos = Vector2.ZERO
var dragging = false
var drag_button = 0
var time_s = 0.0
var interp_hz = 20.0
var visual_profile = {}

static func vec(p) -> Vector3:
	return Vector3(float(p[0]),float(p[2]),-float(p[1]))
static func quat(q) -> Quaternion:
	return Quaternion(float(q[1]),float(q[3]),-float(q[2]),float(q[0])).normalized()

func _ready():
	var world_env = WorldEnvironment.new()
	var env = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("101f2a")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("dce9ed")
	env.ambient_light_energy = 0.8
	world_env.environment = env
	add_child(world_env)
	sun.rotation_degrees = Vector3(-55,-35,0)
	sun.light_energy = 0.9
	add_child(sun)
	camera.fov = 52.0
	camera.near = 0.05
	camera.far = 120.0
	add_child(camera)
	camera.current = true
	add_child(marker_root)
	add_child(effects_root)

func set_profile(profile: Dictionary, hz: float):
	visual_profile = profile
	interp_hz = hz
	sun.shadow_enabled = bool(profile.shadows)
	var v = get_viewport()
	match int(profile.msaa):
		2: v.msaa_3d = Viewport.MSAA_2X
		4: v.msaa_3d = Viewport.MSAA_4X
		_: v.msaa_3d = Viewport.MSAA_DISABLED

func clear_scene():
	if is_instance_valid(scene_root):
		remove_child(scene_root)
		scene_root.queue_free()
	scene_root = null
	for child in marker_root.get_children():
		marker_root.remove_child(child)
		child.queue_free()
	for child in effects_root.get_children():
		effects_root.remove_child(child)
		child.queue_free()
	nodes.clear()
	desired.clear()
	targets.clear()
	markers.clear()
	effects.clear()
	alert_tables.clear()
	zone_valves.clear()
	fan_on = false
	shade_on = false
	shade_mesh = null

func material(c: Color) -> StandardMaterial3D:
	var m = StandardMaterial3D.new()
	m.albedo_color = c
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if c.a < 1.0:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	return m

func load_scene(manifest: Dictionary, bytes: PackedByteArray) -> String:
	var doc = GLTFDocument.new()
	var state = GLTFState.new()
	var err = doc.append_from_buffer(bytes,"",state)
	if err != OK:
		return "GLB: " + error_string(err)
	var imported = doc.generate_scene(state)
	if not imported is Node3D:
		return "GLB sem raiz 3D"
	clear_scene()
	scene_root = imported
	add_child(scene_root)
	for id in manifest.nodes:
		var node = scene_root.find_child(str(manifest.nodes[id]),true,false)
		if node is Node3D:
			nodes[id] = node
	for table in manifest.tables:
		var center = vec(table.center)
		var label = Label3D.new()
		label.text = "SETOR %s  /  MESA %d" % [char(64+int(table.table)), int(table.table)]
		if int(table.table)==7:
			label.text = "CLASSIFICAÇÃO · FRUTAS"
		elif manifest.world == "greenhouse-fruit":
			label.text += " · " + str({"apple":"MAÇÃS","banana":"BANANAS","eggplant":"BERINJELAS"}.get(str(table.rows[0].get("fruit","")),""))
		label.font_size = 36
		label.pixel_size = 0.006
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.modulate = Color("b0d8d1")
		label.position = center + Vector3(0,0.7,0)
		marker_root.add_child(label)
		for r in table.rows:
			var key = "%d:%d" % [int(table.table),int(r.row)]
			var ring = MeshInstance3D.new()
			var mesh = TorusMesh.new()
			mesh.inner_radius = 0.11
			mesh.outer_radius = 0.14
			mesh.rings = 16
			mesh.ring_segments = 8
			ring.mesh = mesh
			ring.material_override = material(Color("61c8b2"))
			ring.position = vec(r.position) + Vector3(0,0.13,0)
			marker_root.add_child(ring)
			markers[key] = ring
			targets[key] = {"table":int(table.table),"row":int(r.row),"object_id":str(r.object_id),"position":vec(r.position)}
			if int(table.table)==7:
				var bin_label = Label3D.new()
				bin_label.text = str({"apple":"MAÇÃS","banana":"BANANAS","eggplant":"BERINJELAS"}.get(str(r.get("fruit","")),"RECIPIENTE"))
				bin_label.font_size = 32
				bin_label.pixel_size = 0.004
				bin_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
				bin_label.position = vec(r.position)+Vector3(0,0.23,0)
				marker_root.add_child(bin_label)
		if int(table.table)==7: continue
		# Visual indication of reported irrigation, not ground truth.
		for i in range(3):
			var drop = MeshInstance3D.new()
			var sphere = SphereMesh.new()
			sphere.radius = 0.035
			sphere.height = 0.07
			sphere.radial_segments = 8
			sphere.rings = 4
			drop.mesh = sphere
			drop.material_override = material(Color("62b5fc"))
			drop.visible = false
			effects_root.add_child(drop)
			effects.append({"node":drop,"center":center+Vector3((i-1)*0.65,0.4,0),"table":int(table.table),"phase":i/3.0})
	if not manifest.tables.is_empty():
		for i in range(12):
			var particle = MeshInstance3D.new()
			var box = BoxMesh.new()
			box.size = Vector3(0.35,0.018,0.018)
			particle.mesh = box
			particle.material_override = material(Color(0.38,0.86,0.95,0.75))
			effects_root.add_child(particle)
			effects.append({"node":particle,"center":Vector3(-5,1.8+(i%3)*0.18,(i%4-1.5)*0.9),"table":0,"phase":i/12.0})
		shade_mesh = MeshInstance3D.new()
		var shade = BoxMesh.new()
		shade.size = Vector3(10.5,0.025,6.0)
		shade_mesh.mesh = shade
		shade_mesh.material_override = material(Color(0.16,0.34,0.42,0.16))
		shade_mesh.position = Vector3(0,2.75,0)
		shade_mesh.visible = false
		effects_root.add_child(shade_mesh)
	if manifest.world == "reference":
		focus_goal = Vector3(0,0.8,0)
		distance_goal = 3.5
	else:
		overview()
	var expected = manifest.nodes.size()
	return "" if nodes.size()==expected else "Nós importados %d/%d" % [nodes.size(),expected]

func update_state(data: Dictionary):
	for item in data.transforms:
		if nodes.has(item.id):
			desired[item.id] = Transform3D(Basis(quat(item.quaternion_wxyz)),vec(item.position))

func set_selection(t: int,r: int,focus_target = false):
	selected_key = "%d:%d" % [t,r]
	if focus_target and targets.has(selected_key):
		follow = false
		focus_goal = targets[selected_key].position
		distance_goal = 4.0

func overview():
	follow = false
	focus_goal = Vector3(0,0.8,0)
	distance_goal = 16.0

func input_camera(event: InputEvent):
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_WHEEL_UP and event.pressed:
			distance_goal = max(1.1,distance_goal*0.88)
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN and event.pressed:
			distance_goal = min(38.0,distance_goal*1.14)
		elif event.button_index in [MOUSE_BUTTON_LEFT,MOUSE_BUTTON_RIGHT,MOUSE_BUTTON_MIDDLE]:
			if event.pressed:
				drag_button = event.button_index
				press_pos = event.position
				dragging = false
			else:
				if drag_button == MOUSE_BUTTON_LEFT and not dragging:
					pick_screen(event.position)
				drag_button = 0
	elif event is InputEventMouseMotion and drag_button != 0:
		if event.position.distance_to(press_pos)>4:
			dragging = true
		if dragging:
			follow = false
			if drag_button == MOUSE_BUTTON_LEFT:
				yaw -= event.relative.x*0.006
				pitch = clamp(pitch+event.relative.y*0.006,0.15,1.48)
			else:
				var right = camera.global_transform.basis.x
				var up = camera.global_transform.basis.y
				focus_goal += (-right*event.relative.x+up*event.relative.y)*distance*0.0015

func pick_screen(p: Vector2):
	var closest = 32.0
	var key = ""
	for k in targets:
		var pos = markers[k].global_position
		if camera.is_position_behind(pos):
			continue
		var d = camera.unproject_position(pos).distance_to(p)
		if d < closest:
			closest = d
			key = k
	if not key.is_empty():
		var t = targets[key]
		selected.emit(t.table,t.row)

func _process(delta):
	time_s += delta
	var a = 1.0-exp(-interp_hz*delta)
	for id in desired:
		if is_instance_valid(nodes.get(id)):
			nodes[id].global_transform = nodes[id].global_transform.interpolate_with(desired[id],a)
	for k in markers:
		var m = markers[k]
		var t = targets[k]
		var id = t.object_id
		if nodes.has(id):
			m.global_position = nodes[id].global_position + Vector3(0,0.13,0)
		var warning = alert_tables.has(t.table)
		m.material_override.albedo_color = Color("ffc46d") if warning else (Color("ffffff") if k == selected_key else Color("61c8b2"))
		var pulse = 1.0+0.22*sin(time_s*5.0) if warning else (1.25 if k == selected_key else 1.0)
		m.scale = Vector3(pulse,1,pulse)
	for e in effects:
		var node = e.node
		if int(e.table)==0:
			node.visible = fan_on
			node.position = e.center + Vector3(fposmod(time_s*2.0+float(e.phase)*10.0,10.0),0,0)
		else:
			node.visible = bool(zone_valves.get(int(e.table),false))
			node.position = e.center - Vector3(0,fposmod(time_s*0.7+float(e.phase)*0.4,0.4),0)
	if is_instance_valid(shade_mesh):
		shade_mesh.visible = shade_on
	if follow:
		focus_goal = robot_focus+Vector3(0,0.75,0)
	focus = focus.lerp(focus_goal,1.0-exp(-6.0*delta))
	distance = lerp(distance,distance_goal,1.0-exp(-7.0*delta))
	camera.position = focus+Vector3(cos(yaw)*cos(pitch),sin(pitch),sin(yaw)*cos(pitch))*distance
	camera.look_at(focus,Vector3.UP)
