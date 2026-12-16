extends SceneTree
const World = preload("res://scripts/world.gd")

func require(condition: bool, message: String) -> bool:
	if not condition:
		push_error("UI smoke: " + message)
		quit(1)
	return condition

func check_layout(view) -> bool:
	if not require(is_instance_valid(view.tabs), "Operator panel was not built"): return false
	if not require(view.tabs.get_tab_count()==5, "Five operator tabs expected"): return false
	if not require(view.header.size.y < 120 and view.net_line.size.x >= 200, "Header collapsed or wrapped vertically"): return false
	if not require(view.main_area.size.y >= 300 and view.view_frame.size.y >= 220, "3D view has insufficient height"): return false
	if not require(view.side.size.x >= 400 and view.tabs.size.y >= 260, "Operator panel has insufficient space"): return false
	var bounds = view.get_global_rect().grow(2.0)
	if not require(bounds.encloses(view.main_area.get_global_rect()), "Main area extends beyond window"): return false
	if not require(bounds.encloses(view.side.get_global_rect()), "Operator panel extends beyond window"): return false
	print("UI layout: canvas=%s header=%s viewport=%s panel=%s" % [view.size,view.header.size,view.view_frame.size,view.side.size])
	return true

func _initialize():
	call_deferred("run")

func run():
	if not require(World.vec([1,2,3]).is_equal_approx(Vector3(1,3,-2)), "Position conversion"): return
	if not require(World.quat([1,0,0,0]).is_equal_approx(Quaternion.IDENTITY), "Orientation conversion"): return
	root.content_scale_size = Vector2i(1280,720)
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
	root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
	root.size = Vector2i(1280,720)
	var view = preload("res://main.tscn").instantiate()
	view.set_meta("offline_smoke",true)
	root.add_child(view)
	for i in range(8): await process_frame
	if not require(is_instance_valid(view.world.camera), "Camera missing"): return
	if not check_layout(view): return
	for i in range(5):
		view.tabs.current_tab=i
		for frame in range(3): await process_frame
		if not check_layout(view): return
	view.tabs.current_tab=0
	root.size=Vector2i(960,540)
	for frame in range(8): await process_frame
	if not check_layout(view): return
	view.toggle_panel()
	await create_timer(0.25).timeout
	if not require(not view.side.visible, "Panel did not collapse"): return
	view.toggle_panel()
	await create_timer(0.25).timeout
	if not check_layout(view): return
	view.toggle_status()
	for frame in range(3): await process_frame
	if not require(not view.status_panel.visible and not view.event_log.visible and view.status_button.visible, "Status did not collapse"): return
	if not check_layout(view): return
	view.toggle_status()
	for frame in range(3): await process_frame
	if not require(view.status_panel.visible and view.event_log.visible, "Status did not expand"): return
	view.robot = {"world":"greenhouse-fruit"}
	view.update_fruit_destinations("greenhouse-fruit")
	view.select_target(7,3)
	if not require(view.row_box.item_count == 3 and view.instruction.text == "Place the eggplant in the purple bin", "Eggplant destination missing"): return
	view.select_target(3,1)
	if not require(view.instruction.text == "Pick up the eggplant from the table", "Eggplant pick instruction missing"): return
	var manifest = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fixture.json"))
	var reason = view.world.load_scene(manifest,FileAccess.get_file_as_bytes("res://tests/fixture.glb"))
	if not require(reason.is_empty(),reason): return
	if not require(view.world.nodes.has("fixture"),"GLB fixture node missing"): return
	view.world.update_state({"transforms":[{"id":"fixture","position":[1,2,3],"quaternion_wxyz":[1,0,0,0]}]})
	if not require(view.world.desired["fixture"].origin.is_equal_approx(Vector3(1,3,-2)),"GLB fixture transform"): return
	print("Godot UI layout and GLB smoke passed")
	quit(0)
