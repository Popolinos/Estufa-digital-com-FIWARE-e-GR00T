extends Control
const Client = preload("res://scripts/client.gd")
const World = preload("res://scripts/world.gd")
const Plot = preload("res://scripts/history_plot.gd")
const TEXT = Color("e5f0ef")
const MUTED = Color("9ab5bd")
const GREEN = Color("61d4b5")
const AMBER = Color("ffc46d")
const RED = Color("f58a8a")
var api = Client.new()
var world = World.new()
var cfg = {}
var profile = {}
var scene_run = ""
var latest_scene = {}
var live_run = ""
var fetching = false
var scene_retry = 0.0
var config_retry = 0.0
var config_pending = false
var online = false
var mqtt_online = false
var mission = {}
var robot = {}
var policy = {}
var modules = {}
var samples = {}
var sample_receipt = {}
var alerts = {}
var pending = {}
var sent_at = {}
var ack_ms = -1
var scene_updates = 0
var scene_rate = 0.0
var rate_time = 0.0
var last_physics = 0.0
var rtf = 0.0
var preview_busy = false
var preview_timer = 0.0
var preview_on = false
var status_line: Label
var mission_line: Label
var pick_diagnostic: Label
var fault_note: Label
var rule_note: Label
var metrics: Label
var net_line: Label
var module_line: Label
var scene_line: Label
var clock_line: Label
var notice: Label
var carried_line: Label
var side: PanelContainer
var tabs: TabContainer
var table_box: OptionButton
var row_box: OptionButton
var instruction: LineEdit
var success_mode: OptionButton
var mode_box: OptionButton
var reported_mode = ""
var automation_note: Label
var control_buttons = []
var mission_buttons = {}
var preview: TextureRect
var preview_label: Label
var preview_toggle: CheckButton
var automation_editor: TextEdit
var air_label: Label
var soil_labels = {}
var actuator_labels = {}
var fault_device: OptionButton
var fault_kind: OptionButton
var fault_probability: SpinBox
var fault_duration: SpinBox
var climate_box: OptionButton
var speed_box: OptionButton
var alert_list: ItemList
var alert_keys = []
var alert_detail: Label
var rule_box: OptionButton
var rule_editor: TextEdit
var rule_records = []
var history_box: OptionButton
var history_data = {}
var history_choices = []
var history_plot
var history_note: Label
var panel_tween: Tween
var weather_lux = 0.0
var event_log: RichTextLabel
var status_panel: PanelContainer
var status_button: Button
var event_lines: Array[String] = []
var vp: SubViewport
var header: HBoxContainer
var main_area: HBoxContainer
var view_frame: Control
var scene_wait: CenterContainer
var offline_ui = false

func style(bg: Color, border: Color, radius = 10) -> StyleBoxFlat:
	var s = StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = border
	s.set_border_width_all(1)
	s.set_corner_radius_all(radius)
	s.content_margin_left = 10
	s.content_margin_right = 10
	s.content_margin_top = 6
	s.content_margin_bottom = 6
	return s
func make_theme() -> Theme:
	var t = Theme.new()
	t.default_font_size = 15
	t.set_color("font_color","Label",TEXT)
	t.set_color("font_color","Button",TEXT)
	t.set_color("font_disabled_color","Button",Color("648089"))
	t.set_stylebox("normal","Button",style(Color("1d3540"),Color("34505b"),7))
	t.set_stylebox("hover","Button",style(Color("294b55"),GREEN,7))
	t.set_stylebox("pressed","Button",style(Color("28584f"),GREEN,7))
	t.set_stylebox("disabled","Button",style(Color("182933"),Color("25343e"),7))
	t.set_stylebox("panel","PanelContainer",style(Color("152833"),Color("304952")))
	t.set_stylebox("panel","TabContainer",style(Color("152833"),Color("304952")))
	return t
func label(parent: Node,text: String, font_size = 15, color = TEXT, wrap = false) -> Label:
	var l = Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size",font_size)
	l.add_theme_color_override("font_color",color)
	# A wrapping label with no assigned width can collapse to a single column,
	# then request hundreds of pixels of height from the enclosing container.
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART if wrap else TextServer.AUTOWRAP_OFF
	if wrap:
		l.custom_minimum_size.x = 260
	else:
		l.clip_text = true
		l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(l)
	return l
func btn(parent: Node,text: String, cb: Callable, command = false) -> Button:
	var b = Button.new()
	b.text = text
	b.pressed.connect(cb)
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(b)
	if command:
		control_buttons.append(b)
		b.disabled = true
	return b
func h(parent: Node) -> HBoxContainer:
	var box = HBoxContainer.new()
	box.add_theme_constant_override("separation",6)
	parent.add_child(box)
	return box
func v(parent: Node) -> VBoxContainer:
	var box = VBoxContainer.new()
	box.add_theme_constant_override("separation",7)
	parent.add_child(box)
	return box
func options(parent: Node, values: Array) -> OptionButton:
	var o = OptionButton.new()
	o.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for value in values:
		o.add_item(str(value))
	parent.add_child(o)
	return o
func section(parent: Node,title: String):
	var l = label(parent,title,13,GREEN)
	l.custom_minimum_size.y = 24
func scroll_tab(name: String) -> VBoxContainer:
	var s = ScrollContainer.new()
	s.name = name
	s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	tabs.add_child(s)
	var box = v(s)
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return box
func _ready():
	offline_ui = bool(get_meta("offline_smoke",false)) or "--ui-offline" in OS.get_cmdline_user_args()
	theme = make_theme()
	var bg = ColorRect.new()
	bg.color = Color("0c1923")
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var margin = MarginContainer.new()
	add_child(margin)
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for k in ["margin_left","margin_right","margin_top","margin_bottom"]:
		margin.add_theme_constant_override(k,12)
	var root = v(margin)
	root.add_theme_constant_override("separation",9)
	header = h(root)
	header.custom_minimum_size.y = 58
	header.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	var brand = v(header)
	brand.custom_minimum_size.x = 360
	brand.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label(brand,"ESTUFA DIGITAL",25,GREEN)
	label(brand,"CENTRAL DE OPERAÇÃO  /  MANISKILL · FIWARE · GR00T",12,MUTED)
	var healthbox = v(header)
	healthbox.custom_minimum_size.x = 300
	healthbox.size_flags_horizontal = Control.SIZE_FILL
	healthbox.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	net_line = label(healthbox,"● Conectando gateway…",14,AMBER)
	clock_line = label(healthbox,"Relógio ambiental —",13,MUTED)
	var panel_button = btn(header,"Painel",toggle_panel)
	panel_button.custom_minimum_size = Vector2(84,36)
	panel_button.size_flags_horizontal = Control.SIZE_SHRINK_END
	panel_button.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	main_area = h(root)
	main_area.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var left = v(main_area)
	left.custom_minimum_size.x = 340
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var bar = h(left)
	btn(bar,"Visão geral",world.overview)
	btn(bar,"Seguir robô",func(): world.follow=true; world.distance_goal=3.2)
	btn(bar,"Focar alvo",func(): world.set_selection(table_box.selected+1,row_box.selected+1,true))
	view_frame = Control.new()
	view_frame.custom_minimum_size = Vector2(340,220)
	view_frame.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	view_frame.size_flags_vertical = Control.SIZE_EXPAND_FILL
	view_frame.clip_contents = true
	left.add_child(view_frame)
	var view = SubViewportContainer.new()
	view.stretch = true
	view_frame.add_child(view)
	view.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	vp = SubViewport.new()
	vp.own_world_3d = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	view.add_child(vp)
	vp.add_child(world)
	view.gui_input.connect(world.input_camera)
	world.selected.connect(select_target)
	scene_wait = CenterContainer.new()
	scene_wait.mouse_filter = Control.MOUSE_FILTER_IGNORE
	view_frame.add_child(scene_wait)
	scene_wait.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var wait_label = Label.new()
	wait_label.text = "Aguardando cena do ManiSkill" if not offline_ui else "Teste offline — sem conexão com o robô"
	wait_label.add_theme_color_override("font_color",MUTED)
	wait_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	scene_wait.add_child(wait_label)
	scene_line = label(left,"Aguardando exportação da cena física…",12,MUTED)
	label(left,"Arraste: orbitar  ·  botão direito: deslocar  ·  scroll: zoom  ·  clique no anel: selecionar objeto",12,MUTED)
	status_panel = PanelContainer.new()
	left.add_child(status_panel)
	var fv = v(status_panel)
	metrics = label(fv,"FPS —   |   Estados/s —   |   RTF —",13,GREEN)
	module_line = label(fv,"Módulos —",12,MUTED)
	status_line = label(fv,"Robô indisponível",14,TEXT)
	var op = PanelContainer.new()
	main_area.add_child(op)
	side = op
	side.custom_minimum_size.x = 420
	side.size_flags_horizontal = Control.SIZE_FILL
	side.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var sb = v(side)
	tabs = TabContainer.new()
	tabs.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sb.add_child(tabs)
	build_operation(scroll_tab("Operação"))
	build_environment(scroll_tab("Ambiente"))
	build_alerts(scroll_tab("Alertas"))
	build_rules(scroll_tab("Regras"))
	build_history(scroll_tab("Histórico"))
	var footer_bar = h(root)
	notice = label(footer_bar,"Aguardando configuração…",13,AMBER)
	status_button = btn(footer_bar,"− Status / log",toggle_status)
	status_button.size_flags_horizontal = Control.SIZE_SHRINK_END
	event_log = RichTextLabel.new()
	event_log.custom_minimum_size.y = 48
	event_log.fit_content = false
	event_log.scroll_active = true
	event_log.add_theme_font_size_override("normal_font_size",12)
	root.add_child(event_log)
	add_child(api)
	api.event_received.connect(on_event)
	api.status_received.connect(on_health)
	api.feedback.connect(on_feedback)
	api.connection_changed.connect(on_connection)
	if offline_ui:
		net_line.text = "● Teste offline"
		notice.text = "Modo de diagnóstico visual. Nenhum comando será enviado."
		api.set_process(false)
	else:
		load_config()
	print("Godot operator UI initialized (offline=%s)" % offline_ui)

func build_operation(b: Node):
	section(b,"MISSÃO / MANUTENÇÃO")
	mission_line = label(b,"idle · aguardando simulação",17,MUTED,true)
	pick_diagnostic = label(b,"VLA: aguardando tarefa",12,MUTED,true)
	carried_line = label(b,"Garra: —",13,MUTED)
	var line = h(b)
	mode_box = options(line,["Manual","Autônomo"])
	btn(line,"Aplicar modo",func(): send("configure",{"mission_mode":"manual" if mode_box.selected==0 else "autonomous"}),true)
	section(b,"DESTINO")
	line = h(b)
	table_box = options(line,["Mesa 1 / A","Mesa 2 / B","Mesa 3 / C","Mesa 4 / D","Mesa 5 / E","Mesa 6 / F"])
	row_box = options(line,["Fileira 1","Fileira 2","Fileira 3","Fileira 4"])
	table_box.item_selected.connect(func(_i): refresh_destination_rows(); apply_fruit_instruction(); world.set_selection(table_box.selected+1,row_box.selected+1))
	row_box.item_selected.connect(func(_i): apply_fruit_instruction(); world.set_selection(table_box.selected+1,row_box.selected+1))
	line = h(b)
	btn(line,"Ir ao alvo",func():send("goto",{"target":target()}),true)
	btn(line,"Home",func():send("home",{}),true)
	instruction = LineEdit.new()
	instruction.text = "Pick up the orange cylinder"
	instruction.max_length = 512
	instruction.placeholder_text = "Instrução para a GR00T (inglês)"
	b.add_child(instruction)
	btn(b,"Manutenção · Pick Up",func():
		if table_box.selected == 6:
			log_line("Selecione um canteiro para colher.")
		else:
			send("pick",{"target":target(),"instruction":instruction.text}),true)
	line = h(b)
	success_mode = options(line,["auto","pick","release","manual"])
	btn(line,"Executar VLA",execute_vla,true)
	section(b,"CONTROLE MANUAL")
	line = h(b)
	btn(line,"Pose inicial",func():send("arm_initial",{}),true)
	btn(line,"Pose transporte",func():send("arm_transport",{}),true)
	line = h(b)
	btn(line,"Abrir garra",func():send("gripper",{"close":false}),true)
	btn(line,"Fechar garra",func():send("gripper",{"close":true}),true)
	line = h(b)
	for op in ["pause","resume","abort"]:
		var name = {"pause":"Pausar","resume":"Retomar","abort":"Abortar"}[op]
		mission_buttons[op] = btn(line,name,mission_action.bind(op),true)
	section(b,"CÂMERAS DO ROBÔ")
	preview = TextureRect.new()
	preview.custom_minimum_size = Vector2(0,146)
	preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	b.add_child(preview)
	preview_label = label(b,"Último frame disponível, sem mover a câmera",12,MUTED,true)
	line = h(b)
	btn(line,"Ver câmera VLA",func():fetch_preview("/preview"))
	preview_toggle = CheckButton.new()
	preview_toggle.text = "Ao vivo"
	preview_toggle.toggled.connect(func(on): preview_on=on)
	line.add_child(preview_toggle)
	btn(b,"Ver câmera da garra (teste)",func():
		preview_toggle.button_pressed=false
		fetch_preview("/wrist")
	)

func execute_vla():
	if robot.get("world", "") != "reference":
		var actual=robot.get("target")
		if not actual is Dictionary or int(actual.table)!=table_box.selected+1 or int(actual.row)!=row_box.selected+1:
			log_line("Posicione o robô no alvo selecionado antes de executar VLA (Ir ao alvo).")
			return
	send("vla",{"instruction":instruction.text,"success_mode":success_mode.get_item_text(success_mode.selected)})

func build_environment(b: Node):
	section(b,"SENSORES GLOBAIS")
	air_label = label(b,"Temperatura —  ·  Umidade —\nLuminosidade —  ·  Clima —",15)
	section(b,"ATUADORES E SETORES")
	for device in ["vent001","tela001"]:
		add_actuator(b,device,"Ventilação" if device=="vent001" else "Sombreamento")
	for i in range(1,7):
		var panel = PanelContainer.new()
		b.add_child(panel)
		var block = v(panel)
		soil_labels[i] = label(block,"Setor %s / Mesa %d · solo —" % [char(64+i),i],14)
		add_actuator(block,"valv%03d"%i,"Irrigação")
	section(b,"RELÓGIO E CLIMA")
	var line = h(b)
	climate_box = options(line,["auto","sol","nublado"])
	speed_box = options(line,["1","10","60","300"])
	speed_box.select(2)
	btn(line,"Aplicar",func():send("configure",{"climate":climate_box.get_item_text(climate_box.selected),"time_scale":int(speed_box.get_item_text(speed_box.selected))}),true)
	section(b,"INJETAR FALHA · DEBUG")
	fault_device = options(b,[])
	fault_kind = options(b,["stuck_actuator","frozen_sensor","noisy_sensor","packet_loss"])
	fault_device.item_selected.connect(func(_i):update_fault_kinds())
	line = h(b)
	label(line,"Perda (0–1)",12,MUTED).custom_minimum_size.x = 76
	fault_probability = SpinBox.new()
	fault_probability.min_value=0.0
	fault_probability.max_value=1.0
	fault_probability.step=0.05
	fault_probability.value=0.5
	line.add_child(fault_probability)
	label(line,"Duração s",12,MUTED).custom_minimum_size.x = 70
	fault_duration = SpinBox.new()
	fault_duration.max_value=86400
	fault_duration.value=0
	line.add_child(fault_duration)
	line=h(b)
	btn(line,"Ativar falha",func():fault(true),true)
	btn(line,"Remover falha",func():fault(false),true)
	fault_note=label(b,"Duração 0 = persistente. Para testar atuador travado, ligue o atuador. Alerta depende da janela de medidas.",12,MUTED,true)

func add_actuator(b: Node,device: String,title: String):
	var line = h(b)
	actuator_labels[device] = label(line,title+" —",13)
	actuator_labels[device].size_flags_horizontal = Control.SIZE_EXPAND_FILL
	btn(line,"ON",func():send("actuate",{"device_id":device,"action":"on"}),true)
	btn(line,"OFF",func():send("actuate",{"device_id":device,"action":"off"}),true)

func build_alerts(b: Node):
	section(b,"ANOMALIAS ATIVAS")
	alert_list=ItemList.new()
	alert_list.custom_minimum_size.y=180
	alert_list.item_selected.connect(func(_i):show_alert())
	b.add_child(alert_list)
	alert_detail=label(b,"Nenhum alerta ativo",14,MUTED,true)
	btn(b,"Focar setor",func():alert_action("focus"))
	btn(b,"Reconhecer alerta",func():alert_action("ack_alert"),true)
	btn(b,"Inspeção visual",func():alert_action("inspect"),true)
	btn(b,"Manutenção · Pick Up",func():alert_action("pick"),true)
	btn(b,"Ver evidência da última missão",show_evidence)
	label(b,"Inspeção registra a imagem, não diagnostica autonomamente. Pick Up não encerra o alerta ambiental.",12,MUTED,true)

func build_rules(b: Node):
	section(b,"REGRAS DE CONTROLE · ORION")
	label(b,"Editor de contrato: ajuste condição, histerese, horário, prioridade e duração. O motor roda no backend.",13,MUTED,true)
	rule_note=label(b,"Aguardando leitura do Orion",12,MUTED,true)
	rule_box=options(b,[])
	rule_box.item_selected.connect(func(i):edit_rule(i))
	var line=h(b)
	btn(line,"Atualizar",load_rules)
	btn(line,"Nova regra",new_rule)
	rule_editor=TextEdit.new()
	rule_editor.custom_minimum_size.y=340
	rule_editor.wrap_mode=TextEdit.LINE_WRAPPING_BOUNDARY
	b.add_child(rule_editor)
	btn(b,"Salvar no Orion",save_rule)
	line=h(b)
	btn(line,"Habilitar regra",func():enable_rule(true))
	btn(line,"Desabilitar regra",func():enable_rule(false))
	label(b,"Para desabilitar, use enabled=false. O backend valida sensores, atuadores e limites. Releitura automática pelo serviço de regras.",12,MUTED,true)
	section(b,"AUTOMAÇÃO POR ANOMALIA")
	label(b,"Modo autônomo só inicia missões se as autorizações abaixo estiverem habilitadas. Use inspect, pick ou manual por tipo de alerta ou por regra exata.",12,MUTED,true)
	automation_editor=TextEdit.new()
	automation_editor.custom_minimum_size.y=180
	b.add_child(automation_editor)
	line=h(b)
	btn(line,"Ler automação",load_automation)
	btn(line,"Salvar automação",save_automation)
	automation_note=label(b,"Ative as permissões e aplique o modo. Os presets abaixo salvam e solicitam o modo autônomo.",12,MUTED,true)
	btn(b,"Autorizar Pick Up em qualquer alerta",func():automation_preset("pick"),true)
	btn(b,"Autorizar inspeção em qualquer alerta",func():automation_preset("inspect"),true)
	btn(b,"Desativar automação",func():automation_preset("manual"),true)

func build_history(b: Node):
	section(b,"HISTÓRICO · CYGNUS / MYSQL")
	btn(b,"Consultar últimos 60 minutos",load_history)
	history_box=options(b,[])
	history_box.item_selected.connect(func(i):show_history(i))
	history_plot=Plot.new()
	history_plot.custom_minimum_size.y=200
	b.add_child(history_plot)
	history_note=label(b,"Selecione uma série numérica. Histórico de estados aparece em texto.",13,MUTED,true)

func load_config():
	if config_pending:return
	config_pending=true
	api.request("/config",func(ok,body,code):
		config_pending=false
		if not ok:
			notice.text="Gateway indisponível / autenticação (%d). Inicie pelo tasks.sh godot."%code
			return
		var data=JSON.parse_string(body.get_string_from_utf8())
		if not data is Dictionary:return
		cfg=data
		profile=cfg.visualization.profiles[cfg.visualization.profile]
		Engine.max_fps=int(profile.fps)
		var requested = Vector2i(int(profile.width),int(profile.height))
		if DisplayServer.get_name() != "headless":
			# Fit the window inside the available screen; keep a 1280x720 logical canvas.
			var available = DisplayServer.screen_get_usable_rect(get_window().current_screen).size - Vector2i(40,80)
			if available.x > 0 and available.y > 0:
				var factor = minf(1.0,minf(float(available.x)/requested.x,float(available.y)/requested.y))
				requested = Vector2i(Vector2(requested)*factor)
		get_window().size=requested
		world.set_profile(profile,float(cfg.visualization.scene_state_hz))
		instruction.text=cfg.missions.default_instruction
		apply_fruit_instruction()
		preview_toggle.button_pressed=int(profile.preview_hz)>0
		preview_on=preview_toggle.button_pressed
		fault_probability.value=float(cfg.faults.packet_loss_probability)
		fault_duration.value=float(cfg.faults.default_duration_s)
		fault_device.clear()
		for d in cfg.devices:fault_device.add_item(d.device_id)
		update_fault_kinds()
		api.start(cfg)
		notice.text="Configuração carregada. Conectando…"
		load_automation()
		load_rules()
	)
func on_connection(connected: bool):
	if not connected:
		online=false
		mqtt_online=false
		net_line.text="● Gateway desconectado · lease expira"
		for id in pending:log_line("Comando sem confirmação: "+str(id))
		pending.clear()
		sent_at.clear()
	update_buttons()
func on_health(data: Dictionary):
	online=bool(data.robot)
	mqtt_online=bool(data.mqtt)
	var r=data.get("run_id")
	if r!=null and str(r)!=live_run:
		live_run=str(r)
		reset_view()
	net_line.text="● MQTT %s  ·  Robô %s"%["OK" if mqtt_online else "OFF","ONLINE" if online else "OFF"]
	net_line.add_theme_color_override("font_color",GREEN if online else AMBER)
	update_buttons()
func reset_view():
	world.clear_scene()
	scene_wait.show()
	scene_run=""
	latest_scene.clear()
	sent_at.clear()
	mission.clear()
	robot.clear()
	policy.clear()
	samples.clear()
	sample_receipt.clear()
	alerts.clear()
	pending.clear()
	preview.texture=null
	refresh_alerts()
	refresh_environment()
	last_physics=0.0
	scene_line.text="Nova execução. Aguardando cena…"
func on_event(topic: String,data: Dictionary):
	if topic.begins_with("availability/"):
		modules[data.module]=data.online
		if data.module=="robot" and data.online:
			if live_run!=str(data.run_id):
				live_run=str(data.run_id)
				reported_mode=""
				reset_view()
			online=true
		elif data.module=="robot":online=false
		update_buttons()
		return
	if str(data.get("run_id",""))!=live_run:return
	match topic:
		"scene/state":
			scene_updates+=1
			latest_scene=data
			last_physics=float(data.physics_time_s)
			if scene_run==live_run:world.update_state(data)
		"robot/state":
			robot=data
			update_fruit_destinations(str(data.world))
			world.robot_focus=Vector3(float(data.pose[0]),0,-float(data.pose[1]))
			carried_line.text="Garra: "+str(data.carried_object if data.carried_object!=null else "livre")+(" · retenção ativa" if data.carry_locked else "")
			status_line.text="Robô · %s / %s"%[data.world,data.state]
		"mission/state":
			mission=data
			mission_line.text="%s · %s%s%s"%[data.state,data.phase,(" · "+str(data.outcome)) if data.outcome!=null else "",("\n"+str(data.reason)) if data.get("reason")!=null else ""]
			var current_mode=str(data.get("mode","manual"))
			if current_mode!=reported_mode:
				reported_mode=current_mode
				mode_box.select(1 if current_mode=="autonomous" else 0)
			update_buttons()
		"policy/state":
			policy=data
			var lift=data.get("lift_m")
			var grip=data.get("grasped")
			pick_diagnostic.text="VLA · tentativa %s · ações %s/%s\nGarra: %s · elevação: %s · %s"%[str(data.get("attempt",1)),str(data.actions),str(data.get("action_budget","—")),"—" if grip==null else ("agarrado" if grip else "livre"),"—" if lift==null else "%.1f cm"%(float(lift)*100.0),str(data.get("end_reason") if data.get("end_reason")!=null else "em execução")]
		_:
			if topic.begins_with("environment/sample/"):
				samples[data.device_id]=data.values
				sample_receipt[data.device_id]=Time.get_ticks_msec()
				refresh_environment()
			elif topic.begins_with("alerts/"):
				if data.status=="resolved":alerts.erase(data.alert_id)
				else:alerts[data.alert_id]=data
				refresh_alerts()
			elif topic.begins_with("acks/"):
				on_feedback({"type":"ack","command_id":data.command_id,"status":data.status,"message":data.reason})
func on_feedback(data: Dictionary):
	var cid=str(data.get("command_id",""))
	var name=str(pending.get(cid,"Comando"))
	var state=str(data.get("status",data.get("type","")))
	var detail=data.get("message")
	if data.get("type")=="ack" and sent_at.has(cid):
		ack_ms=Time.get_ticks_msec()-int(sent_at[cid])
		sent_at.erase(cid)
	log_line("%s · %s%s"%[name,state,(" · "+str(detail)) if detail!=null else ""])
	if name=="fault" and state in ["succeeded","failed","rejected","error"]:
		fault_note.text="Falha: "+state+(" · "+str(detail) if detail!=null else "")
	if state in ["error","rejected","succeeded","failed","aborted","timed_out","paused","resumed"]:pending.erase(cid)
func log_line(s: String):
	notice.text=s
	event_lines.append(s)
	if event_lines.size()>15:event_lines.pop_front()
	event_log.text="\n".join(event_lines)
	event_log.scroll_to_line(event_lines.size()-1)
func update_buttons():
	var enabled=online and api.connected
	for b in control_buttons:b.disabled=not enabled
	var state=mission.get("state","")
	mission_buttons.pause.disabled=not enabled or state!="running"
	mission_buttons.resume.disabled=not enabled or state!="paused"
	mission_buttons.abort.disabled=not enabled or state not in ["paused","running"]
func target() -> Dictionary:
	return {"table":table_box.selected+1,"row":row_box.selected+1}
func refresh_destination_rows():
	var previous = row_box.selected
	row_box.clear()
	if table_box.selected == 6:
		row_box.add_item("Maçãs · vermelho")
		row_box.add_item("Bananas · amarelo")
		row_box.add_item("Berinjelas · roxo (lado oposto)")
	else:
		for i in range(1,5): row_box.add_item("Fileira %d" % i)
	row_box.select(clamp(previous,0,row_box.item_count-1))

func fruit_kind(t: int) -> String:
	if t == 3 or t == 6: return "eggplant"
	return "apple" if t <= 2 else "banana"

func apply_fruit_instruction():
	if robot.get("world", "") != "greenhouse-fruit": return
	var t = table_box.selected+1
	if t == 7:
		instruction.text = ["Place the apple in the red bin", "Place the banana in the yellow bin", "Place the eggplant in the purple bin"][row_box.selected]
		success_mode.select(2)
	else:
		instruction.text = "Pick up the %s from the table" % fruit_kind(t)
		success_mode.select(0)

func update_fruit_destinations(world_name: String):
	var fruit_mode = world_name == "greenhouse-fruit"
	if fruit_mode and table_box.item_count == 6:
		for i in range(6):
			table_box.set_item_text(i,"Mesa %d · %s" % [i+1,{"apple":"Maçã","banana":"Banana","eggplant":"Berinjela"}[fruit_kind(i+1)]])
		table_box.add_item("Classificação de frutas")
		refresh_destination_rows()
		apply_fruit_instruction()
	elif not fruit_mode and table_box.item_count == 7:
		if table_box.selected == 6: table_box.select(0)
		table_box.remove_item(6)
		for i in range(6): table_box.set_item_text(i,"Mesa %d / %s" % [i+1,char(65+i)])
		refresh_destination_rows()
		instruction.text = "Pick up the orange cylinder"
		success_mode.select(0)

func select_target(t: int,r: int):
	if t>table_box.item_count: return
	table_box.select(t-1)
	refresh_destination_rows()
	row_box.select(r-1)
	apply_fruit_instruction()
	world.set_selection(t,r,true)
	log_line("Alvo: mesa %d · fileira %d"%[t,r])
func send(op: String,params: Dictionary):
	if not online:
		log_line("Robô indisponível. Comando não enviado.")
		return
	var id=api.command(op,params)
	if id.is_empty():log_line("Falha ao enviar comando")
	else:
		pending[id]=op
		sent_at[id]=Time.get_ticks_msec()
		log_line(op+" · enviado ao gateway, aguardando ACK")
func mission_action(op: String):
	if mission.get("mission_id")!=null:send(op,{"mission_id":mission.mission_id})
func update_fault_kinds():
	if fault_device.selected<0:return
	var device=fault_device.get_item_text(fault_device.selected)
	fault_kind.clear()
	if device.begins_with("valv") or device in ["vent001","tela001"]:
		fault_kind.add_item("stuck_actuator")
	elif device!="gw001":
		fault_kind.add_item("frozen_sensor")
		fault_kind.add_item("noisy_sensor")
	fault_kind.add_item("packet_loss")
	fault_kind.select(0)
func fault(enabled: bool):
	if fault_device.selected<0:return
	send("fault",{"device_id":fault_device.get_item_text(fault_device.selected),"kind":fault_kind.get_item_text(fault_kind.selected),"enabled":enabled,"probability":fault_probability.value,"duration_s":fault_duration.value})
func refresh_environment():
	var a=samples.get("dht001",{})
	var l=samples.get("ldr001",{})
	var m=samples.get("met001",{})
	var g=samples.get("gw001",{})
	air_label.text="Ar %s °C   ·   UR %s %%\nLuz %s lux   ·   Radiação %s W/m²"%[a.get("t","—"),a.get("h","—"),l.get("l","—"),m.get("r","—")]
	clock_line.text="Dia %s · %s · ×%s"%[g.get("d","—"),g.get("c","—"),g.get("x","—")]
	for i in range(1,7):
		var d=samples.get("solo%03d"%i,{})
		soil_labels[i].text="Setor %s / Mesa %d · solo %s"%[char(64+i),i,"%.1f %%"%(100*float(d.m)) if d.has("m") else "—"]
	for d in actuator_labels:
		var s=samples.get(d,{}).get("s","—")
		var title="Irrigação" if d.begins_with("valv") else ("Ventilação" if d=="vent001" else "Sombreamento")
		actuator_labels[d].text=title+" · "+str(s)
		actuator_labels[d].add_theme_color_override("font_color",GREEN if s=="ON" else MUTED)
	world.fan_on=samples.get("vent001",{}).get("s")=="ON"
	world.shade_on=samples.get("tela001",{}).get("s")=="ON"
	for i in range(1,7):world.zone_valves[i]=samples.get("valv%03d"%i,{}).get("s")=="ON"
	world.sun.light_energy=clamp(float(m.get("r",300))/700.0,0.15,1.2)
func refresh_alerts():
	var previous=""
	var selected=alert_list.get_selected_items()
	if not selected.is_empty() and selected[0]<alert_keys.size():previous=alert_keys[selected[0]]
	alert_keys=alerts.keys()
	alert_list.clear()
	world.alert_tables.clear()
	for id in alert_keys:
		var a=alerts[id]
		var index=alert_list.add_item("%s · %s · %s"%[a.zone_id,a.rule_id,a.status])
		alert_list.set_item_custom_fg_color(index,AMBER if a.severity!="critical" else RED)
		if a.target!=null:world.alert_tables[int(a.target.table)]=true
		if id==previous:alert_list.select(index)
	if alert_list.get_selected_items().is_empty() and not alert_keys.is_empty():alert_list.select(0)
	show_alert()
func current_alert() -> Dictionary:
	var selected=alert_list.get_selected_items()
	if selected.is_empty():return {}
	return alerts.get(alert_keys[selected[0]],{})
func show_alert():
	var a=current_alert()
	alert_detail.text="Nenhum alerta ativo" if a.is_empty() else "%s\nSetor: %s · %s\n%s"%[a.message,a.zone_id,a.status,JSON.stringify(a.evidence)]
func alert_action(op: String):
	var a=current_alert()
	if a.is_empty():return
	if op=="ack_alert":send(op,{"alert_id":a.alert_id});return
	if a.target==null:return
	select_target(int(a.target.table),int(a.target.row))
	if op=="inspect":send(op,{"alert_id":a.alert_id,"target":a.target})
	elif op=="pick":send(op,{"target":a.target,"instruction":instruction.text})
func show_evidence():
	var f=mission.get("evidence_file")
	if f==null or str(f).is_empty():log_line("Sem evidência nesta missão");return
	preview_on=false
	preview_toggle.button_pressed=false
	tabs.current_tab=0
	fetch_preview("/inspection/"+str(f))
func fetch_preview(path: String):
	if preview_busy:return
	preview_busy=true
	api.request(path,func(ok,body,code):
		preview_busy=false
		if not ok:
			preview_label.text="Imagem indisponível (%d)"%code
			return
		var im=Image.new()
		if im.load_jpg_from_buffer(body)==OK:
			preview.texture=ImageTexture.create_from_image(im)
			if path=="/wrist":
				preview_label.text="Câmera experimental da garra · último frame"
			else:
				preview_label.text="Evidência de inspeção" if path.begins_with("/inspection/") else "Câmera principal da VLA · último frame RGB"
	)
func fetch_scene():
	if fetching or live_run.is_empty() or not online:return
	fetching=true
	var run=live_run
	api.request("/scene",func(ok,body,code):
		if not ok or run!=live_run:
			fetching=false
			scene_line.text="Cena física ainda indisponível (%d)"%code
			return
		var manifest=JSON.parse_string(body.get_string_from_utf8())
		if not manifest is Dictionary or manifest.run_id!=run:
			fetching=false
			return
		api.request("/scene/"+run+".glb",func(good,bytes,err):
			fetching=false
			if not good or run!=live_run:
				scene_line.text="Falha no GLB (%d)"%err
				return
			var reason=world.load_scene(manifest,bytes)
			scene_run=run if reason.is_empty() or reason.begins_with("Nós importados") else ""
			scene_wait.visible = scene_run.is_empty()
			if scene_run.is_empty():
				push_warning("Scene import failed: " + reason)
			scene_line.text="%s · %d nós móveis · %d avisos de exportação %s"%[manifest.world,manifest.nodes.size(),manifest.warnings.size(),reason]
			if not latest_scene.is_empty():world.update_state(latest_scene)
			refresh_environment()
			refresh_alerts()
		,HTTPClient.METHOD_GET,{},api.max_scene_bytes)
	)
func load_rules():
	api.request("/rules",func(ok,body,code):
		if not ok:
			rule_note.text="Falha Orion (%d): %s"%[code,body.get_string_from_utf8().left(400)]
			log_line(rule_note.text)
			return
		var data=JSON.parse_string(body.get_string_from_utf8())
		if not data is Array:return
		rule_records=data
		rule_note.text="%d regras carregadas do Orion"%rule_records.size()
		rule_box.clear()
		for r in rule_records:rule_box.add_item(str(r.get("name",r.id)))
		if not rule_records.is_empty():
			rule_box.select(0)
			edit_rule(0)
		else:rule_editor.text=""
	)
func edit_rule(i: int):
	var r=rule_records[i]
	var result={}
	for k in ["id","name","description","enabled","priority","refActuator","action","condition","window","maxMinutes"]:
		result[k]=r.get(k,{"description":"","condition":{},"window":{},"maxMinutes":0}.get(k))
	rule_editor.text=JSON.stringify(result,"  ")
func new_rule():
	rule_editor.text=JSON.stringify({"id":"urn:ngsi-ld:ControlRule:"+api.uuid(),"name":"Irrigação setor A","description":"","enabled":false,"priority":1,"refActuator":"urn:ngsi-ld:IrrigationValve:001","action":"on","condition":{"sensor":"urn:ngsi-ld:SoilSensor:001","attribute":"soilMoisture","operator":"below","trigger":0.24,"release":0.30,"holdMinutes":0},"window":{},"maxMinutes":60},"  ")
func enable_rule(enabled: bool):
	var data=JSON.parse_string(rule_editor.text)
	if not data is Dictionary:
		log_line("Selecione ou crie uma regra antes de habilitar.")
		return
	data["enabled"]=enabled
	rule_editor.text=JSON.stringify(data,"  ")
	save_rule()
func save_rule():
	var data=JSON.parse_string(rule_editor.text)
	if not data is Dictionary:log_line("JSON inválido");return
	api.request("/rules",func(ok,body,code):
		log_line("Regra salva; aguarde releitura" if ok else "Regra rejeitada (%d): %s"%[code,body.get_string_from_utf8().left(240)])
		if ok:load_rules()
	,HTTPClient.METHOD_PUT,data)
func automation_preset(action: String):
	var enabled=action!="manual"
	var data={"auto_inspection":action=="inspect","auto_pick":action=="pick","automatic_by_rule":{"effect":action,"packet_loss":action,"frozen":action,"noise":action}}
	api.request("/automation",func(ok,body,code):
		if not ok:
			log_line("Automação rejeitada (%d): %s"%[code,body.get_string_from_utf8().left(240)])
			return
		automation_editor.text=JSON.stringify(data,"  ")
		log_line("Autorizações salvas; solicitando modo "+("autônomo" if enabled else "manual"))
		send("configure",{"mission_mode":"autonomous" if enabled else "manual"})
	,HTTPClient.METHOD_PUT,data)
func load_automation():
	api.request("/automation",func(ok,body,code):
		if not ok:log_line("Falha ao ler automação (%d): %s"%[code,body.get_string_from_utf8().left(400)]);return
		var data=JSON.parse_string(body.get_string_from_utf8())
		if data is Dictionary:
			automation_editor.text=JSON.stringify(data,"  ")
			automation_note.text="Pick Up: %s | Inspeção: %s | Ações por tipo: %s"%[str(data.get("auto_pick",false)),str(data.get("auto_inspection",false)),str(data.get("automatic_by_rule",{}))]
	)
func save_automation():
	var data=JSON.parse_string(automation_editor.text)
	if not data is Dictionary:log_line("JSON de automação inválido");return
	api.request("/automation",func(ok,body,code):
		log_line("Automação salva; aguarde releitura" if ok else "Automação rejeitada (%d): %s"%[code,body.get_string_from_utf8().left(240)])
		if ok:load_automation()
	,HTTPClient.METHOD_PUT,data)
func load_history():
	api.request("/history?minutes="+str(int(cfg.visualization.history_minutes)),func(ok,body,code):
		if not ok:history_note.text="Histórico indisponível (%d)"%code;return
		var data=JSON.parse_string(body.get_string_from_utf8())
		if not data is Dictionary:return
		history_data=data.get("series",{})
		history_choices.clear()
		history_box.clear()
		for id in history_data:
			for k in history_data[id]:
				if history_data[id][k] is Array:
					history_choices.append([id,k])
					history_box.add_item(id.replace("urn:ngsi-ld:","")+" · "+k)
		if not history_choices.is_empty():show_history(0)
		else:history_note.text="Sem séries no período. Aguarde amostras do Cygnus."
	)
func show_history(i: int):
	var c=history_choices[i]
	var points=history_data[c[0]][c[1]]
	if not points.is_empty() and (points[0][1] is float or points[0][1] is int):
		history_plot.set_series(points,c[1])
		history_note.text="%d pontos · último: %s"%[points.size(),points.back()[1]]
	else:
		history_plot.set_series([],"")
		var lines=[]
		for p in points.slice(max(0,points.size()-10)):lines.append(Time.get_datetime_string_from_unix_time(int(p[0]))+" UTC · "+str(p[1]))
		history_note.text="\n".join(lines)
func toggle_status():
	var expanded = not status_panel.visible
	status_panel.visible = expanded
	event_log.visible = expanded
	status_button.text = "− Status / log" if expanded else "+ Status / log"

func toggle_panel():
	if panel_tween and panel_tween.is_running():panel_tween.kill()
	if side.visible:
		panel_tween=create_tween()
		panel_tween.tween_property(side,"modulate:a",0.0,0.16)
		panel_tween.tween_callback(side.hide)
	else:
		side.show()
		panel_tween=create_tween()
		panel_tween.tween_property(side,"modulate:a",1.0,0.18)
var prior_physics=0.0
func _process(delta):
	if offline_ui:
		return
	if cfg.is_empty():
		config_retry-=delta
		if config_retry<=0:
			config_retry=3.0
			load_config()
		return
	scene_retry-=delta
	if online and scene_run!=live_run and scene_retry<=0:
		scene_retry=float(cfg.visualization.ui_scene_retry_s)
		fetch_scene()
	preview_timer-=delta
	if preview_on and online and tabs.current_tab==0 and side.visible and preview_timer<=0:
		preview_timer=1.0/max(0.5,float(profile.preview_hz))
		fetch_preview("/preview")
	rate_time+=delta
	if rate_time>=1.0:
		scene_rate=scene_updates/rate_time
		rtf=max(0.0,(last_physics-prior_physics)/rate_time)
		prior_physics=last_physics
		scene_updates=0
		rate_time=0
		var inf=policy.get("inference_ms")
		var exe=policy.get("execution_ms")
		metrics.text="FPS %d  ·  Estados/s %.1f  ·  RTF %.2f  ·  VLA %s ms  ·  ação %s ms"%[Engine.get_frames_per_second(),scene_rate,rtf,"%.0f"%float(inf) if inf!=null else "—","%.0f"%float(exe) if exe!=null else "—"]
		var statuses=[]
		for m in ["robot","esp32","rules","gateway"]:statuses.append(m+": "+("OK" if modules.get(m,false) else "—"))
		module_line.text="  |  ".join(statuses)+("  |  ACK %d ms"%ack_ms if ack_ms>=0 else "  |  ACK —")
		# Display age of environmental samples separately from transport status.
		var age=Time.get_ticks_msec()-int(sample_receipt.get("dht001",0))
		air_label.add_theme_color_override("font_color",AMBER if age>float(cfg.visualization.ui_sample_stale_s)*1000 else TEXT)
