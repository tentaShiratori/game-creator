extends CharacterBody2D

const DrawUtil := preload("res://scripts/draw_util.gd")

const SPEED := 70.0
const GRAVITY := 1400.0

var direction: int = -1
var alive: bool = true

@onready var visual: Node2D = $Visual
@onready var edge_ray: RayCast2D = $EdgeRay
@onready var hitbox: Area2D = $Hitbox


func _ready() -> void:
	add_to_group("enemy")
	_build_visual()
	hitbox.body_entered.connect(_on_hitbox_body_entered)


func _physics_process(delta: float) -> void:
	if not alive:
		return

	if not is_on_floor():
		velocity.y += GRAVITY * delta
	velocity.x = float(direction) * SPEED
	move_and_slide()

	edge_ray.position.x = 14.0 * float(direction)
	edge_ray.force_raycast_update()
	if is_on_wall() or (is_on_floor() and not edge_ray.is_colliding()):
		direction *= -1
		visual.scale.x = float(direction)

	for body in hitbox.get_overlapping_bodies():
		_on_hitbox_body_entered(body)


func stomp() -> void:
	if not alive:
		return
	alive = false
	velocity = Vector2.ZERO
	collision_layer = 0
	collision_mask = 0
	hitbox.set_deferred("monitoring", false)
	visual.scale.y = 0.35
	visual.modulate = Color(0.55, 0.55, 0.55)
	GameState.add_score(200)
	await get_tree().create_timer(0.35).timeout
	queue_free()


func _on_hitbox_body_entered(body: Node) -> void:
	if not alive or not body.is_in_group("player"):
		return
	var player := body as CharacterBody2D
	if player == null:
		return
	var stomping := player.velocity.y > 40.0 and player.global_position.y < global_position.y - 8.0
	if stomping:
		stomp()
		if player.has_method("bounce_from_stomp"):
			player.bounce_from_stomp()
	elif player.has_method("hurt"):
		player.hurt(global_position)


func _build_visual() -> void:
	if visual.get_child_count() > 0:
		return
	var body := DrawUtil.rect_polygon(Vector2(26, 20), Color(0.55, 0.28, 0.62))
	body.position = Vector2(0, -11)
	visual.add_child(body)
	var eye := DrawUtil.circle_polygon(2.4, Color(0.98, 0.92, 0.55), 10)
	eye.position = Vector2(-5, -13)
	visual.add_child(eye)
	var eye2 := DrawUtil.circle_polygon(2.4, Color(0.98, 0.92, 0.55), 10)
	eye2.position = Vector2(5, -13)
	visual.add_child(eye2)
