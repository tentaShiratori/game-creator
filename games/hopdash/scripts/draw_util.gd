extends RefCounted

static func ui_font() -> Font:
	var font := SystemFont.new()
	font.font_names = PackedStringArray(["Yu Gothic UI", "Meiryo", "MS Gothic", "Segoe UI"])
	return font


static func apply_label_font(label: Label, size: int) -> void:
	label.add_theme_font_override("font", ui_font())
	label.add_theme_font_size_override("font_size", size)


static func rect_polygon(size: Vector2, color: Color) -> Polygon2D:
	var poly := Polygon2D.new()
	var hw := size.x * 0.5
	var hh := size.y * 0.5
	poly.polygon = PackedVector2Array([
		Vector2(-hw, -hh),
		Vector2(hw, -hh),
		Vector2(hw, hh),
		Vector2(-hw, hh),
	])
	poly.color = color
	return poly


static func circle_polygon(radius: float, color: Color, points: int = 16) -> Polygon2D:
	var poly := Polygon2D.new()
	var verts := PackedVector2Array()
	for i in points:
		var angle := TAU * float(i) / float(points)
		verts.append(Vector2(cos(angle), sin(angle)) * radius)
	poly.polygon = verts
	poly.color = color
	return poly
