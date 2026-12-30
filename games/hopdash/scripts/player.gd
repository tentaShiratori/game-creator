extends CharacterBody2D

const SHEET := preload("res://assets/player_sheet.png")
const FRAME_SIZE := 32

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

var sprite: AnimatedSprite2D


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


func current_animation() -> String:
	if sprite == null:
		return ""
	return sprite.animation


func _update_visual() -> void:
	visual.scale.x = float(facing)
	if sprite == null:
		return

	var next := "idle"
	if not is_on_floor():
		next = "jump" if velocity.y < 0.0 else "fall"
		sprite.speed_scale = 1.0
	elif absf(velocity.x) > 16.0:
		next = "run"
		sprite.speed_scale = clampf(absf(velocity.x) / WALK_SPEED, 0.75, 1.7)
	else:
		sprite.speed_scale = 1.0

	if sprite.animation != next:
		sprite.play(next)


func _build_visual() -> void:
	if visual.get_child_count() > 0:
		return

	var frames := SpriteFrames.new()
	_add_sheet_animation(frames, "idle", 0, 0, 4, 4.0)
	_add_sheet_animation(frames, "run", 1, 0, 6, 10.0)
	_add_sheet_animation(frames, "jump", 2, 0, 2, 6.0)
	_add_sheet_animation(frames, "fall", 2, 2, 2, 6.0)

	sprite = AnimatedSprite2D.new()
	sprite.sprite_frames = frames
	sprite.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	sprite.centered = true
	sprite.scale = Vector2(2, 2)
	sprite.position = Vector2(0, -32)
	visual.add_child(sprite)
	sprite.play("idle")


func _add_sheet_animation(
	frames: SpriteFrames,
	anim_name: String,
	row: int,
	start_col: int,
	count: int,
	fps: float,
) -> void:
	frames.add_animation(anim_name)
	frames.set_animation_loop(anim_name, true)
	frames.set_animation_speed(anim_name, fps)
	for i in count:
		var atlas := AtlasTexture.new()
		atlas.atlas = SHEET
		atlas.region = Rect2((start_col + i) * FRAME_SIZE, row * FRAME_SIZE, FRAME_SIZE, FRAME_SIZE)
		atlas.filter_clip = true
		frames.add_frame(anim_name, atlas)
