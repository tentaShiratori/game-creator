extends Area2D

const DrawUtil := preload("res://scripts/draw_util.gd")

var taken: bool = false


func _ready() -> void:
	add_to_group("coin")
	body_entered.connect(_on_body_entered)
	if get_node_or_null("Visual") == null:
		var visual := DrawUtil.circle_polygon(9.0, Color(0.98, 0.82, 0.22), 14)
		visual.name = "Visual"
		add_child(visual)
		var inner := DrawUtil.circle_polygon(4.5, Color(0.95, 0.62, 0.12), 12)
		inner.name = "Inner"
		add_child(inner)


func _physics_process(_delta: float) -> void:
	for body in get_overlapping_bodies():
		_on_body_entered(body)


func _process(delta: float) -> void:
	rotate(delta * 2.4)


func collect() -> void:
	if taken:
		return
	taken = true
	GameState.add_coin()
	queue_free()


func _on_body_entered(body: Node) -> void:
	if body.is_in_group("player"):
		collect()
