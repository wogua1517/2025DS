# Untitled - By: liudo - Tue Jul 29 2025

import time
from pyb import Servo
s1 = Servo(1) # servo on position 1 (P7)


while True:
    s1.angle(45) # move to 45 degrees
    print('转到45度')
    time.sleep(5)
    s1.angle(90) # move to 45 degrees
    print('转到90度')
    time.sleep(5)
