extends Control
var points: Array = []
var title = ""
func set_series(p: Array, label: String):
	points = p
	title = label
	queue_redraw()
func _draw():
	var rect = Rect2(Vector2(36,12),size-Vector2(48,40))
	if rect.size.x<20 or rect.size.y<20:return
	var font = ThemeDB.fallback_font
	for i in range(5):
		var y = rect.position.y+rect.size.y*i/4.0
		draw_line(Vector2(rect.position.x,y),Vector2(rect.end.x,y),Color("29434c"))
	if points.size()<2:
		draw_string(font,Vector2(12,38),"Sem dados suficientes",HORIZONTAL_ALIGNMENT_LEFT,-1,13,Color("a7c1c6"))
		return
	var ymin = INF
	var ymax = -INF
	for p in points:
		ymin = min(ymin,float(p[1]))
		ymax = max(ymax,float(p[1]))
	var span = max(0.001,ymax-ymin)
	var start = float(points.front()[0])
	var duration = max(1.0,float(points.back()[0])-start)
	var line = PackedVector2Array()
	for p in points:
		line.append(Vector2(rect.position.x+(float(p[0])-start)/duration*rect.size.x,rect.end.y-(float(p[1])-ymin)/span*rect.size.y))
	draw_polyline(line,Color("62d5b9"),2.0,true)
	draw_string(font,Vector2(1,14),"%.2f"%ymax,HORIZONTAL_ALIGNMENT_LEFT,-1,11,Color("b6c9d1"))
	draw_string(font,Vector2(1,rect.end.y),"%.2f"%ymin,HORIZONTAL_ALIGNMENT_LEFT,-1,11,Color("b6c9d1"))
	draw_string(font,Vector2(38,size.y-5),title,HORIZONTAL_ALIGNMENT_LEFT,-1,12,Color("b6c9d1"))
