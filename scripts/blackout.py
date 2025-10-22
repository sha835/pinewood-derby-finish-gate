from rgbmatrix import RGBMatrix, RGBMatrixOptions

opts = RGBMatrixOptions()
opts.hardware_mapping = "adafruit-hat"
opts.rows = 32
opts.cols = 64
opts.chain_length = 4
opts.panel_type = "FM6127"
opts.gpio_slowdown = 4
opts.pixel_mapper_config = "Rotate:180;U-mapper;Rotate:180"
opts.drop_privileges = False

m = RGBMatrix(options=opts)

off = m.CreateFrameCanvas()
off.Fill(0,0,0)                 # fill the *entire* off-screen buffer black
off = m.SwapOnVSync(off)        # IMPORTANT: capture returned canvas
import time; time.sleep(5)
