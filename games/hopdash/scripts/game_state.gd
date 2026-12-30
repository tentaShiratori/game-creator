extends Node

const START_LIVES := 3

var lives: int = START_LIVES
var score: int = 0
var coins: int = 0
var spawn_position: Vector2 = Vector2(80, 400)


func reset_run() -> void:
	lives = START_LIVES
	score = 0
	coins = 0


func add_score(amount: int) -> void:
	score += amount


func add_coin() -> void:
	coins += 1
	score += 100
	if coins > 0 and coins % 20 == 0:
		lives += 1
