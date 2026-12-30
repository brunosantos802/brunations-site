import sys
from PIL import Image
src, out, W, H, m = sys.argv[1], sys.argv[2], 1568, 1176, 0.04
im = Image.open(src).convert("RGBA"); im = im.crop(im.getchannel("A").getbbox())
s = min(W * (1 - 2*m) / im.width, H * (1 - 2*m) / im.height)
im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
c = Image.new("RGBA", (W, H), (0, 0, 0, 0)); c.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
c.save(out, "WEBP", quality=88, method=6); c.save(out.rsplit(".", 1)[0] + "-preview.png"); print(c.size, s)
