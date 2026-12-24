"""App icon: a white path bouncing off a yellow line, on jet black."""
import cairocffi as c, sys
def art(g, s, mono=False):
    g.set_line_cap(c.LINE_CAP_BUTT); g.set_line_join(c.LINE_JOIN_MITER)
    g.set_source_rgb(*((1, 1, 1) if mono else (.941, .725, .043))); g.set_line_width(s*.055); g.move_to(s*.24, s*.715); g.line_to(s*.76, s*.715); g.stroke()
    g.set_source_rgb(1, 1, 1); g.set_line_width(s*.065); g.move_to(s*.27, s*.33); g.line_to(s*.455, s*.60); g.line_to(s*.73, s*.27); g.stroke()
def make(p, s, bg=True, scale=1.0, mono=False):
    f = c.ImageSurface(c.FORMAT_ARGB32, s, s); g = c.Context(f)
    if bg: g.set_source_rgb(0, 0, 0); g.paint()
    g.translate(s*(1-scale)/2, s*(1-scale)/2); g.scale(scale, scale); art(g, s, mono); f.write_to_png(p)
if __name__ == '__main__':
    make('docs/icon.png', 192); make('android/res/drawable-nodpi/fg.png', 432, False, .82); make('android/res/mipmap-xxxhdpi/ic.png', 192); make('android/res/drawable-nodpi/ic_stat.png', 96, False, 1.4, True)
