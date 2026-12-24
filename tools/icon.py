"""App icon: a white path ricocheting off a line, on emerald."""
import cairocffi as c, sys
def art(g, s):
    g.set_line_cap(c.LINE_CAP_ROUND); g.set_line_join(c.LINE_JOIN_ROUND)
    g.set_source_rgb(.03, .22, .16); g.set_line_width(s*.062); g.move_to(s*.25, s*.70); g.line_to(s*.75, s*.62); g.stroke()
    g.set_source_rgb(1, 1, 1); g.set_line_width(s*.075); g.move_to(s*.27, s*.31); g.line_to(s*.46, s*.585); g.line_to(s*.70, s*.30); g.stroke()
    g.arc(s*.70, s*.30, s*.082, 0, 7); g.fill()
def make(p, s, bg=True, scale=1.0, white=False):
    f = c.ImageSurface(c.FORMAT_ARGB32, s, s); g = c.Context(f)
    if bg:
        q = c.LinearGradient(0, 0, 0, s); q.add_color_stop_rgb(0, .20, .85, .58); q.add_color_stop_rgb(1, .05, .60, .40); g.set_source(q); g.paint()
    g.translate(s*(1-scale)/2, s*(1-scale)/2); g.scale(scale, scale); art(g, s); f.write_to_png(p)
if __name__ == '__main__':
    make('docs/icon.png', 192); make('android/res/drawable-nodpi/fg.png', 432, False, .74); make('android/res/mipmap-xxxhdpi/ic.png', 192); make('android/res/drawable-nodpi/ic_stat.png', 96, False, 1.25)
