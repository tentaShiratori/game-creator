extends Area2D

const DrawUtil := preload("res://scripts/draw_util.gd")

signal reached

var triggered: bool = false


func _ready() -> void:
	add_to_group("goal")
	body_entered.connect(_on_body_entered)
	_build_visual()


func _physics_process(_delta: float) -> void:
	if triggered:
		return
	for body in get_overlapping_bodies():
		_on_body_entered(body)


func _on_body_entered(body: Node) -> void:
	if triggered or not body.is_in_group("player"):
		return
	triggered = true
	reached.emit()


func _build_visual() -> void:
	var pole := DrawUtil.rect_polygon(Vector2(6, 96), Color(0.85, 0.85, 0.88))
	pole.position = Vector2(0, -48)
	add_child(pole)
	var flag := Polygon2D.new()
	flag.polygon = PackedVector2Array([
		Vector2(3, -92),
		Vector2(42, -78),
		Vector2(3, -64),
	])
	flag.color = Color(0.90, 0.28, 0.32)
	add_child(flag)
	var base := DrawUtil.rect_polygon(Vector2(28, 10), Color(0.35, 0.38, 0.42))
	base.position = Vector2(0, -5)
	add_child(base)
