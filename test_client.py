import socketio
import time

sio = socketio.Client()

@sio.event
def connect():
    print("Connected")
    start = time.time()
    sio.emit('move_mouse', {'x': 500, 'y': 500, 'screen_left': 0, 'screen_top': 0})
    print(f"Emitted in {time.time() - start}")

sio.connect('http://localhost:5000')
time.sleep(2)
sio.disconnect()
