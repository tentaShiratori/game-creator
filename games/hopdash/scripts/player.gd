extends CharacterBody2D

const DrawUtil := preload("res://scripts/draw_util.gd")

const WALK_SPEED := 190.0
const RUN_SPEED := 300.0
const ACCEL := 1400.0
const AIR_ACCEL := 900.0
const FRICTION := 1600.0
const GRAVITY := 1400.0
const JUMP_VELOCITY := -560.0
const JUMP_CUT_MULTIPLIER := 0.42
const COYOTE_TIME := 0.10
const JUMP_BUFFER := 0.12
const STOMP_BOUNCE := -320.0
const HURT_INVINCIBLE := 1.2

signal died
signal stomped_enemy

var facing: int = 1
var coyote_timer: float = 0.0
var jump_buffer_timer: float = 0.0
var jumping: bool = false
var invincible_timer: float = 0.0
var control_enabled: bool = true
var spawn_position: Vector2 = Vector2.ZERO

@onready var visual: Node2D = $Visual
@onready var camera: Camera2D = $Camera2D


func _ready() -> void:
	spawn_position = global_position
	add_to_group("player")
	_build_visual()
	camera.make_current()


func _physics_process(delta: float) -> void:
	if invincible_timer > 0.0:
		invincible_timer -= delta
		visual.modulate.a = 0.45 if fmod(invincible_timer, 0.16) < 0.08 else 1.0
	else:
		visual.modulate.a = 1.0

	if not control_enabled:
		velocity.x = move_toward(velocity.x, 0.0, FRICTION * delta)
		if not is_on_floor():
			velocity.y += GRAVITY * delta
		move_and_slide()
		_update_visual()
		return

	var direction := Input.get_axis("move_left", "move_right")
	var running := Input.is_action_pressed("dash")
	var max_speed := RUN_SPEED if running else WALK_SPEED

	if is_on_floor():
		coyote_timer = COYOTE_TIME
	else:
		coyote_timer = maxf(coyote_timer - delta, 0.0)
		velocity.y += GRAVITY * delta

	if Input.is_action_just_pressed("jump"):
		jump_buffer_timer = JUMP_BUFFER
	else:
		jump_buffer_timer = maxf(jump_buffer_timer - delta, 0.0)

	if jump_buffer_timer > 0.0 and coyote_timer > 0.0:
		velocity.y = JUMP_VELOCITY
		jumping = true
		jump_buffer_timer = 0.0
		coyote_timer = 0.0

	if jumping and Input.is_action_just_released("jump") and velocity.y < 0.0:
		velocity.y *= JUMP_CUT_MULTIPLIER
		jumping = false

	if is_on_floor() and velocity.y >= 0.0:
		jumping = false

	var accel := ACCEL if is_on_floor() else AIR_ACCEL
	if direction != 0.0:
		facing = 1 if direction > 0.0 else -1
		velocity.x = move_toward(velocity.x, direction * max_speed, accel * delta)
	else:
		var friction := FRICTION if is_on_floor() else FRICTION * 0.35
		velocity.x = move_toward(velocity.x, 0.0, friction * delta)

	move_and_slide()
	_handle_ceiling_bumps()
	_update_visual()


func bounce_from_stomp() -> void:
	velocity.y = STOMP_BOUNCE
	jumping = true
	stomped_enemy.emit()


func hurt(_from_position: Vector2) -> void:
	if invincible_timer > 0.0 or not control_enabled:
		return
	died.emit()


func respawn_at(pos: Vector2) -> void:
	global_position = pos
	velocity = Vector2.ZERO
	invincible_timer = HURT_INVINCIBLE
	control_enabled = true
	jumping = false


func freeze() -> void:
	control_enabled = false
	velocity = Vector2.ZERO


func _handle_ceiling_bumps() -> void:
	if not is_on_ceiling():
		return
	for i in get_slide_collision_count():
		var collision := get_slide_collision(i)
		if collision.get_normal().y < 0.7:
			continue
		var collider := collision.get_collider()
		if collider != null and collider.has_method("bump"):
			collider.bump()


func _update_visual() -> void:
	visual.scale.x = float(facing)


func _build_visual() -> void:
	if visual.get_child_count() > 0:
		return
	var body := DrawUtil.rect_polygon(Vector2(20, 26), Color(0.95, 0.76, 0.28))
	body.position = Vector2(0, -15)
	visual.add_child(body)
	var eye_l := DrawUtil.circle_polygon(2.2, Color(0.12, 0.16, 0.22), 10)
	eye_l.position = Vector2(-4, -20)
	visual.add_child(eye_l)
	var eye_r := DrawUtil.circle_polygon(2.2, Color(0.12, 0.16, 0.22), 10)
	eye_r.position = Vector2(4, -20)
	visual.add_child(eye_r)
	var cap := DrawUtil.rect_polygon(Vector2(22, 6), Color(0.86, 0.32, 0.24))
	cap.position = Vector2(1, -29)
	visual.add_child(cap)
