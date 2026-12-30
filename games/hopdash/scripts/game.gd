extends Node2D

const DrawUtil := preload("res://scripts/draw_util.gd")
const PlayerScene := preload("res://scenes/player.tscn")
const EnemyScene := preload("res://scenes/enemy.tscn")
const CoinScene := preload("res://scenes/coin.tscn")
const GoalScene := preload("res://scenes/goal.tscn")
const BumpBlockScene := preload("res://scenes/bump_block.tscn")

const LEVEL_WIDTH := 3200.0
const LEVEL_HEIGHT := 540.0
const GROUND_Y := 480.0
const KILL_Y := 620.0
const SPAWN := Vector2(96, 450)

var player: CharacterBody2D
var hud_score: Label
var hud_coins: Label
var hud_lives: Label
var banner: Label
var overlay: ColorRect
var finished: bool = false
var dying: bool = false
var demo_mode: String = ""


func _ready() -> void:
	_build_background()
	_build_level()
	_spawn_actors()
	_build_hud()
	_refresh_hud()
	demo_mode = _read_demo_mode()
	if OS.get_environment("HOPDASH_CHECK") == "1":
		call_deferred("_run_headless_check")
	elif OS.get_environment("HOPDASH_SCREENSHOT") != "":
		call_deferred("_capture_screenshot")


func _process(_delta: float) -> void:
	if player == null:
		return
	if OS.get_environment("HOPDASH_CHECK") != "1":
		_apply_demo_input()
	if not finished and not dying and player.global_position.y > KILL_Y:
		_on_player_died()
	_refresh_hud()
	if finished and Input.is_action_just_pressed("restart"):
		GameState.reset_run()
		get_tree().reload_current_scene()


func _read_demo_mode() -> String:
	var from_env := OS.get_environment("HOPDASH_DEMO")
	if from_env != "":
		return from_env
	return _web_query_param("demo")


func _web_query_param(name: String) -> String:
	if not OS.has_feature("web"):
		return ""
	var window: Variant = JavaScriptBridge.get_interface("window")
	if window != null:
		return _query_value(str(window.location.search), name)
	var raw: Variant = JavaScriptBridge.eval("String(window.location.search || '')")
	if raw == null:
		return ""
	return _query_value(str(raw), name)


func _query_value(search: String, name: String) -> String:
	var query := search
	if query.begins_with("?"):
		query = query.substr(1)
	if query == "" or query == "<null>":
		return ""
	for pair in query.split("&"):
		if pair == "":
			continue
		var parts := pair.split("=")
		if parts[0] == name:
			return parts[1] if parts.size() > 1 else ""
	return ""


func _apply_demo_input() -> void:
	if demo_mode == "":
		return
	# Keep the verification demo running so idle/run/jump poses can be captured.
	player.invincible_timer = maxf(player.invincible_timer, 0.25)
	if demo_mode == "run":
		Input.action_press("move_right")
	elif demo_mode == "jump":
		if player.is_on_floor():
			Input.action_press("jump")
		elif player.velocity.y < -80.0:
			Input.action_release("jump")


func _build_background() -> void:
	var sky := DrawUtil.rect_polygon(Vector2(LEVEL_WIDTH + 400, 800), Color(0.45, 0.72, 0.92))
	sky.position = Vector2(LEVEL_WIDTH * 0.5, 270)
	sky.z_index = -20
	add_child(sky)

	for i in 8:
		var hill := DrawUtil.circle_polygon(90.0 + float(i % 3) * 18.0, Color(0.38, 0.68, 0.48), 18)
		hill.position = Vector2(180.0 + float(i) * 400.0, 500)
		hill.z_index = -15
		add_child(hill)

	for i in 6:
		var cloud := DrawUtil.circle_polygon(28.0, Color(0.95, 0.97, 1.0, 0.9), 14)
		cloud.position = Vector2(140.0 + float(i) * 520.0, 90.0 + float(i % 2) * 30.0)
		cloud.z_index = -12
		add_child(cloud)
		var cloud2 := DrawUtil.circle_polygon(20.0, Color(0.95, 0.97, 1.0, 0.9), 12)
		cloud2.position = cloud.position + Vector2(26, 6)
		cloud2.z_index = -12
		add_child(cloud2)


func _build_level() -> void:
	# Ground segments with pits.
	_add_platform(0, GROUND_Y, 700, 80, Color(0.36, 0.62, 0.34), Color(0.55, 0.38, 0.22))
	_add_platform(820, GROUND_Y, 560, 80, Color(0.36, 0.62, 0.34), Color(0.55, 0.38, 0.22))
	_add_platform(1520, GROUND_Y, 520, 80, Color(0.36, 0.62, 0.34), Color(0.55, 0.38, 0.22))
	_add_platform(2180, GROUND_Y, 1020, 80, Color(0.36, 0.62, 0.34), Color(0.55, 0.38, 0.22))

	# Floating platforms.
	_add_platform(280, 400, 140, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(500, 340, 120, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(900, 390, 150, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(1280, 370, 130, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(1680, 390, 160, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(2060, 410, 100, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))
	_add_platform(2460, 380, 140, 24, Color(0.62, 0.48, 0.30), Color(0.48, 0.34, 0.20))

	# Ceiling so the camera stays framed.
	_add_platform(-40, -40, LEVEL_WIDTH + 80, 40, Color(0.45, 0.72, 0.92), Color(0.45, 0.72, 0.92))
	_add_platform(-40, 0, 40, LEVEL_HEIGHT + 80, Color(0.45, 0.72, 0.92), Color(0.45, 0.72, 0.92))
	_add_platform(LEVEL_WIDTH, 0, 40, LEVEL_HEIGHT + 80, Color(0.45, 0.72, 0.92), Color(0.45, 0.72, 0.92))


func _spawn_actors() -> void:
	player = PlayerScene.instantiate()
	player.global_position = SPAWN
	add_child(player)
	player.died.connect(_on_player_died)
	var camera: Camera2D = player.get_node("Camera2D")
	camera.limit_left = 0
	camera.limit_top = 0
	camera.limit_right = int(LEVEL_WIDTH)
	camera.limit_bottom = int(LEVEL_HEIGHT)
	camera.limit_smoothed = true

	_spawn_enemy(Vector2(560, GROUND_Y))
	_spawn_enemy(Vector2(1100, GROUND_Y))
	_spawn_enemy(Vector2(1760, GROUND_Y))
	_spawn_enemy(Vector2(2500, GROUND_Y))
	_spawn_enemy(Vector2(980, 390))

	_spawn_coin(Vector2(320, 360))
	_spawn_coin(Vector2(350, 360))
	_spawn_coin(Vector2(540, 300))
	_spawn_coin(Vector2(760, 430))
	_spawn_coin(Vector2(940, 350))
	_spawn_coin(Vector2(1320, 330))
	_spawn_coin(Vector2(1600, 430))
	_spawn_coin(Vector2(1720, 350))
	_spawn_coin(Vector2(2080, 370))
	_spawn_coin(Vector2(2300, 430))
	_spawn_coin(Vector2(2500, 340))
	_spawn_coin(Vector2(2700, 430))

	_spawn_block(Vector2(430, 400), true)
	_spawn_block(Vector2(462, 400), true)
	_spawn_block(Vector2(1180, 400), true)
	_spawn_block(Vector2(1880, 400), false)

	var goal := GoalScene.instantiate()
	goal.global_position = Vector2(3040, GROUND_Y)
	add_child(goal)
	goal.reached.connect(_on_goal_reached)


func _build_hud() -> void:
	var layer := CanvasLayer.new()
	layer.name = "HUD"
	add_child(layer)

	var panel := ColorRect.new()
	panel.color = Color(0.08, 0.12, 0.18, 0.72)
	panel.position = Vector2(12, 12)
	panel.size = Vector2(420, 78)
	layer.add_child(panel)

	hud_score = _make_label(layer, Vector2(24, 18), 20)
	hud_coins = _make_label(layer, Vector2(24, 42), 20)
	hud_lives = _make_label(layer, Vector2(220, 18), 20)

	var help := _make_label(layer, Vector2(24, 500), 16)
	help.text = "移動: ←→ / A D    ジャンプ: Space / Z（長押しで高く）    ダッシュ: Shift / X    リスタート: R / Enter"

	overlay = ColorRect.new()
	overlay.color = Color(0.05, 0.07, 0.10, 0.0)
	overlay.size = Vector2(960, 540)
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(overlay)

	banner = _make_label(layer, Vector2(0, 220), 36)
	banner.size = Vector2(960, 80)
	banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	banner.text = ""


func _make_label(layer: CanvasLayer, pos: Vector2, size: int) -> Label:
	var label := Label.new()
	label.position = pos
	DrawUtil.apply_label_font(label, size)
	label.add_theme_color_override("font_color", Color(0.98, 0.97, 0.92))
	label.add_theme_color_override("font_outline_color", Color(0.08, 0.10, 0.14))
	label.add_theme_constant_override("outline_size", 4)
	layer.add_child(label)
	return label


func _refresh_hud() -> void:
	if hud_score == null:
		return
	hud_score.text = "スコア  %d" % GameState.score
	hud_coins.text = "コイン  %d" % GameState.coins
	hud_lives.text = "残機  %d" % GameState.lives


func _add_platform(x: float, y: float, w: float, h: float, top: Color, body: Color) -> void:
	var platform := StaticBody2D.new()
	platform.collision_layer = 1
	platform.collision_mask = 0
	platform.position = Vector2(x + w * 0.5, y + h * 0.5)
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(w, h)
	shape.shape = rect
	platform.add_child(shape)
	var fill := DrawUtil.rect_polygon(Vector2(w, h), body)
	platform.add_child(fill)
	var cap := DrawUtil.rect_polygon(Vector2(w, minf(12.0, h)), top)
	cap.position = Vector2(0, -h * 0.5 + minf(12.0, h) * 0.5)
	platform.add_child(cap)
	add_child(platform)


func _spawn_enemy(pos: Vector2) -> void:
	var enemy := EnemyScene.instantiate()
	enemy.global_position = pos
	add_child(enemy)


func _spawn_coin(pos: Vector2) -> void:
	var coin := CoinScene.instantiate()
	coin.global_position = pos
	add_child(coin)


func _spawn_block(pos: Vector2, coin: bool) -> void:
	var block := BumpBlockScene.instantiate()
	block.global_position = pos
	block.contains_coin = coin
	add_child(block)


func _on_player_died() -> void:
	if dying or finished:
		return
	dying = true
	player.freeze()
	GameState.lives -= 1
	_refresh_hud()
	if GameState.lives <= 0:
		finished = true
		_show_banner("ゲームオーバー\nR / Enter でリスタート")
		return
	_show_banner("ミス！")
	if OS.get_environment("HOPDASH_CHECK") == "1":
		return
	await get_tree().create_timer(0.8).timeout
	GameState.score = 0
	GameState.coins = 0
	get_tree().reload_current_scene()


func _on_goal_reached() -> void:
	if finished or dying:
		return
	finished = true
	player.freeze()
	GameState.add_score(1000)
	_refresh_hud()
	_show_banner("ステージクリア！\nR / Enter でリスタート")


func _show_banner(text: String) -> void:
	banner.text = text
	overlay.color = Color(0.05, 0.07, 0.10, 0.45)


func _capture_screenshot() -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var path := OS.get_environment("HOPDASH_SCREENSHOT")
	var image := get_viewport().get_texture().get_image()
	image.save_png(path)
	print("SCREENSHOT_SAVED ", path)
	get_tree().quit()


func _run_headless_check() -> void:
	var failures: PackedStringArray = []
	await get_tree().physics_frame
	await get_tree().physics_frame

	if player == null:
		failures.append("player missing")
		_finish_check(failures)
		return

	# Movement
	var start_x := player.global_position.x
	Input.action_press("move_right")
	for i in 18:
		await get_tree().physics_frame
	if player.global_position.x <= start_x + 20.0:
		failures.append("player did not move right")
	if player.has_method("current_animation") and player.current_animation() != "run":
		failures.append("run animation did not play while moving")
	Input.action_release("move_right")
	await _wait_until_grounded()
	for i in 20:
		await get_tree().physics_frame
	if player.has_method("current_animation") and player.current_animation() != "idle":
		failures.append("idle animation did not play while standing")

	# Variable jump: short tap vs hold
	await _wait_until_grounded()
	var ground_y := player.global_position.y
	Input.action_press("jump")
	await get_tree().physics_frame
	Input.action_release("jump")
	var short_peak := ground_y
	var saw_jump_anim := false
	var saw_fall_anim := false
	for i in 28:
		await get_tree().physics_frame
		short_peak = minf(short_peak, player.global_position.y)
		if player.has_method("current_animation"):
			if player.current_animation() == "jump":
				saw_jump_anim = true
			elif player.current_animation() == "fall":
				saw_fall_anim = true
	if not saw_jump_anim:
		failures.append("jump animation did not play while rising")
	if not saw_fall_anim:
		failures.append("fall animation did not play while falling")
	await _wait_until_grounded()

	Input.action_press("jump")
	for i in 10:
		await get_tree().physics_frame
	Input.action_release("jump")
	var long_peak := ground_y
	for i in 36:
		await get_tree().physics_frame
		long_peak = minf(long_peak, player.global_position.y)
	if short_peak >= ground_y - 8.0:
		failures.append("short jump did not leave the ground")
	if long_peak >= short_peak - 8.0:
		failures.append("held jump was not higher than short jump")
	await _wait_until_grounded()

	# Coin pickup
	var coins_before := GameState.coins
	var coin := get_tree().get_first_node_in_group("coin")
	if coin:
		player.global_position = coin.global_position
		player.velocity = Vector2.ZERO
		for i in 8:
			await get_tree().physics_frame
		if GameState.coins <= coins_before:
			failures.append("coin was not collected")
	else:
		failures.append("no coin in stage")

	# Stomp enemy
	var enemy: Node = null
	for node in get_tree().get_nodes_in_group("enemy"):
		if node.get("alive") == true:
			enemy = node
			break
	if enemy:
		var score_before := GameState.score
		player.global_position = enemy.global_position + Vector2(0, -36)
		player.velocity = Vector2(0, 220)
		var stomped := false
		for i in 24:
			await get_tree().physics_frame
			if not is_instance_valid(enemy) or enemy.get("alive") == false:
				stomped = true
				break
		if not stomped:
			failures.append("stomp did not defeat enemy")
		elif GameState.score < score_before + 200:
			failures.append("stomp did not add score")
	else:
		failures.append("no enemy in stage")

	# Side hit causes a miss
	var lives_before := GameState.lives
	var enemy2: Node = null
	for node in get_tree().get_nodes_in_group("enemy"):
		if node.get("alive") == true:
			enemy2 = node
			break
	if enemy2:
		dying = false
		player.respawn_at(enemy2.global_position + Vector2(-18, 0))
		player.invincible_timer = 0.0
		player.velocity = Vector2.ZERO
		for i in 24:
			await get_tree().physics_frame
			if dying or GameState.lives < lives_before:
				break
		if GameState.lives >= lives_before and not dying:
			failures.append("side hit did not cost a life")
		# Death reloads the scene; remaining checks need a live tree.
		if dying or GameState.lives < lives_before:
			dying = false
			player.respawn_at(SPAWN)
			player.invincible_timer = 0.0
			banner.text = ""
			overlay.color = Color(0.05, 0.07, 0.10, 0.0)
	else:
		failures.append("second enemy missing for side-hit check")

	# Goal
	var goal := get_tree().get_first_node_in_group("goal")
	if goal:
		dying = false
		finished = false
		player.respawn_at(goal.global_position + Vector2(0, -8))
		player.velocity = Vector2.ZERO
		for i in 16:
			await get_tree().physics_frame
		if not finished:
			failures.append("goal did not clear the stage")
	else:
		failures.append("goal missing")

	_finish_check(failures)


func _wait_until_grounded() -> void:
	for i in 90:
		if player.is_on_floor():
			return
		await get_tree().physics_frame


func _finish_check(failures: PackedStringArray) -> void:
	if failures.is_empty():
		print("HOPDASH_CHECK_PASS")
		get_tree().quit(0)
	else:
		for item in failures:
			print("HOPDASH_CHECK_FAIL ", item)
		get_tree().quit(1)
