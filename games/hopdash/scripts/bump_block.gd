extends StaticBody2D

const DrawUtil := preload("res://scripts/draw_util.gd")

var used: bool = false
var contains_coin: bool = true

@onready var visual: Polygon2D = $Visual
@onready var mark: Label = $Mark


func _ready() -> void:
	add_to_group("bump_block")
	DrawUtil.apply_label_font(mark, 18)
	mark.add_theme_color_override("font_color", Color(0.25, 0.16, 0.08))


func bump() -> void:
	if used:
		return
	used = true
	visual.color = Color(0.45, 0.38, 0.28)
	mark.text = ""
	var start_y := position.y
	position.y -= 6.0
	var tween := create_tween()
	tween.tween_property(self, "position:y", start_y, 0.12)
	if contains_coin:
		GameState.add_coin()
		GameState.add_score(50)
