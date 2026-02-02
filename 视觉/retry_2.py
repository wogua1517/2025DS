'''
绿激光追红激光走黑框
适配 OpenMV Cam（无 car 库、无屏幕、使用按钮控制）
'''

import sensor, image, time
from pyb import Servo, Pin, LED
from time import sleep

sensor.reset()
sensor.set_pixformat(sensor.RGB565)
sensor.set_framesize(sensor.QVGA)
sensor.skip_frames(time=2000)

clock = time.clock()





# ===== 全局引脚定义（只初始化一次）=====
button_func = Pin("P5", Pin.IN, Pin.PULL_UP)  # 功能切换
button_reset = Pin("P6", Pin.IN, Pin.PULL_UP)  # 复位
button_pause = Pin("P4", Pin.IN, Pin.PULL_UP)  # 暂停


# LED 指示灯（用于反馈状态）
led = LED(1)  # 使用红灯

# 初始化舵机（P7 水平，P8 垂直）
servo_rotation_hw = Servo(1)  # P7
servo_pitch_hw = Servo(2)     # P8

# 包装舵机对象，支持角度记录
class FakeServoObj:
    def __init__(self, servo_obj, init_angle=90):
        self.servo_obj = servo_obj
        self.current_angle = init_angle

    def angle(self, angle, speed_ms=None):
        if angle < 0:
            angle = 0
        elif angle > 180:
            angle = 180
        if speed_ms is None:
            self.servo_obj.angle(angle)
        else:
            self.servo_obj.angle(angle, speed_ms)
        self.current_angle = angle

    def degree_state(self):
        return self.current_angle

# 模拟 car.servo_motor 接口
class LaserServo:
    def __init__(self):
        self.s1 = FakeServoObj(servo_rotation_hw, 90)
        self.s2 = FakeServoObj(servo_pitch_hw, 90)
        self.laser_pin = Pin("P9", Pin.OUT_PP)  # 激光控制引脚

    def vout_on(self):
        self.laser_pin.high()

    def vout_off(self):
        self.laser_pin.low()

    def channel_on(self, *args):
        pass  # OpenMV 默认开启 PWM

    def channel_off(self, *args):
        pass

    def degree(self, servo_obj, angle, speed_ms=None):
        servo_obj.angle(angle, speed_ms)

# 创建 servo 实例
servo = LaserServo()
servo_rotation = servo.s1
servo_pitch = servo.s2

# 初始化激光
servo.vout_on()
servo.degree(servo_rotation, 135)
servo.degree(servo_pitch, 135)

# ==================== 全局变量 ====================
pencil_points = [[67, 30], [248, 16], [294, 216], [37, 229], [166, 110]]  #铅笔画的方形的定点坐标和中心点坐标，共5组
laser_on_pencil_servo_value = [[102.243, 72.6351], [79.8784, 71.8379], [79.5676, 96.3784], [102.689, 96.5541], [91.6757, 84.8243], [102.392, 72.3919], [79.7973, 71.7027], [79.6081, 95.6487], [102.851, 96.2297], [91.3379, 84.4189]] #激光在铅笔痕迹上时，舵机的角度。用于校准
servo_rotation_value = 90  #两个舵机的当前角度。建议固定初值为90。
servo_pitch_value = 90
servo_rotation_limit = [30, 110]  #两个舵机的限位值，按需设置
servo_pitch_limit = [30, 110]
servo_rotation_direction = False    #自转轴舵机的方向，数值增加，光点向右为真，反之为伪
servo_pitch_direction = True    #仰俯轴舵机的方向，数值增加，光点向下为真，反之为伪
taruge_rect_in_QQVGA = []   #A4纸黑线的定点坐标列表
function_running_num = 0 #当前运行功能选择

# ===== 按钮去抖状态变量 =====
_last_button_func = 1
_last_button_reset = 1
_last_button_pause = 1

# ===== 按钮去抖时间（ms）=====
DEBOUNCE_MS = 50
_last_press_time = 0


#0：停留在第一页面，没运行，
#1：停留在第二页面没运行，
#2：摄像头校准与激光棒自动校准，
#3：题目2绕铅笔路径，
#4：A4靶纸黑框的校准环节
#5：绕A4靶纸黑框

red_threshold = [(15, 75, 20, 90, 0, 60)]   #红色光点阈值
green_threshold = [(50, 100, -65, -15, -15, 40)]    #绿色光点阈值
laser_threshold = [(30, 100, 15, 127, 15, 127)]  # 更宽松的红色检测
black_line_threshold = [(0, 30, -20, 20, -20, 20)]   #黑线阈值

clock = time.clock()

# ==================== 摄像头设置 ====================
def sensor_set_QVGA_dark():
    sensor.reset()
    sensor.set_pixformat(sensor.RGB565)
    sensor.set_framesize(sensor.QVGA)
    sensor.set_vflip(True)  #根据你的硬件调整
    sensor.set_hmirror(True)
    sensor.set_brightness(0)   #设置亮度
    sensor.set_contrast(0) #对比度
    sensor.set_auto_exposure(False, exposure_us=500)  #曝光速度
sensor_set_QVGA_dark()

# ==================== 激光移动函数 ====================
def laser_move_by_degress(rotation, pitch):
    global servo_rotation, servo_pitch, servo_rotation_limit, servo_pitch_limit
    if servo_rotation_limit[0] < rotation < servo_rotation_limit[1]:
        servo.degree(servo_rotation, rotation)
    if servo_pitch_limit[0] < pitch < servo_pitch_limit[1]:
        servo.degree(servo_pitch, pitch)

def laser_move_increment(x, y):
    global servo_rotation, servo_pitch, servo_rotation_value, servo_pitch_value, \
        servo_rotation_limit, servo_pitch_limit, servo_rotation_direction, servo_pitch_direction
    if not servo_rotation_direction:
        x = -x
    if not servo_pitch_direction:
        y = -y
    if servo_rotation_limit[0] < servo_rotation_value + x < servo_rotation_limit[1]:
        servo_rotation_value += x
        servo.degree(servo_rotation, servo_rotation_value)
    if servo_pitch_limit[0] < servo_pitch_value + y < servo_pitch_limit[1]:
        servo_pitch_value += y
        servo.degree(servo_pitch, servo_pitch_value)

def laser_move_to_traget_close_loop(target_x, target_y, laser_x, laser_y):
    laser_move_increment((target_x - laser_x)*0.03, (target_y - laser_y)*0.03)

# ==================== 校准函数 ====================
def cam_calibration():
    global pencil_points
    pencil_points = []  # 清空原有数据

    # 设置摄像头参数
    sensor.set_brightness(-3)
    sensor.set_contrast(3)
    # 关闭自动曝光
    sensor.set_auto_exposure(False, exposure_us=500)
    sensor.set_auto_whitebal(False)        # 关闭白平衡，避免颜色偏移

    # 暂时关闭舵机（如果你是手动移动激光）
    servo.channel_off(servo_rotation)
    servo.channel_off(servo_pitch)

    print("校准开始：请依次按下按钮，将激光对准铅笔点（最多5个点）")
    led.on()
    count = 0

    while count < 5:
        img = sensor.snapshot()
        blobs = img.find_blobs(laser_threshold, pixels_threshold=10, area_threshold=10)

        # 调试：打印检测结果
        if blobs:
            # 取最大的红点
            largest_blob = max(blobs, key=lambda b: b.pixels())
            cx, cy = largest_blob.cx(), largest_blob.cy()
            print(f"✅ 检测到激光点：({cx}, {cy}), 面积: {largest_blob.pixels()}")
            img.draw_cross(cx, cy, color=(0, 255, 0), size=10)  # 在图像上画十字
        else:
            print("❌ 未检测到激光点")  # 调试信息

        # 检查按钮是否按下（使用全局 button_func）
        if button_func.value() == 0:  # 按钮按下
            if blobs:
                pencil_points.append([cx, cy])
                count += 1
                print(f"📌 已记录第 {count} 个点: ({cx}, {cy})")
                led.off()
                time.sleep_ms(200)
                led.on()
                # 等待按钮释放
                while button_func.value() == 0:
                    time.sleep_ms(10)
            else:
                print("⚠️ 未检测到激光点，无法记录！")

        time.sleep_ms(50)  # 小延时，避免 CPU 占用过高

    print("🎉 校准完成！已记录5个点：", pencil_points)
    led.off()

    # 恢复舵机控制
    servo.channel_on(servo_rotation)
    servo.channel_on(servo_pitch)



# ==================== 激光校准程序 ====================
def laser_calibration():
    global laser_threshold, pencil_points, laser_on_pencil_servo_value
    sensor.set_brightness(-3)
    sensor.set_contrast(3)
    sensor.set_auto_exposure(False, exposure_us=500)
    servo.channel_on(servo_rotation)
    servo.channel_on(servo_pitch)
    laser_move_by_degress(90, 90)
    laser_point_stable_n = 0
    move_pencil_step_tot = 30
    move_pencil_point_n = 0
    move_pencil_step_n = 0
    laser_calibration_enter_mode = True
    loop = True
    print("激光校准开始，请等待激光点稳定在铅笔点上...")
    led.on()
    while loop:
        img = sensor.snapshot()
        blobs = img.find_blobs(laser_threshold)
        if blobs:
            cx, cy = blobs[0].cx(), blobs[0].cy()
            img.draw_cross(cx, cy, color=(0, 0, 0))
            if move_pencil_point_n == 4:
                x = (pencil_points[0][0] - pencil_points[4][0]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[4][0]
                y = (pencil_points[0][1] - pencil_points[4][1]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[4][1]
            else:
                x = (pencil_points[move_pencil_point_n + 1][0] - pencil_points[move_pencil_point_n][0]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[move_pencil_point_n][0]
                y = (pencil_points[move_pencil_point_n + 1][1] - pencil_points[move_pencil_point_n][1]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[move_pencil_point_n][1]
            laser_move_to_traget_close_loop(x, y, cx, cy)
            if not laser_calibration_enter_mode:
                move_pencil_step_n += 1
                if move_pencil_step_n > move_pencil_step_tot:
                    laser_calibration_enter_mode = True
                    move_pencil_step_n = 0
                    move_pencil_point_n += 1
                    if move_pencil_point_n > 4:
                        loop = False
                        print("激光校准完成！")
                        led.off()
            if laser_calibration_enter_mode:
                if abs(cx - pencil_points[move_pencil_point_n][0]) < 3 and abs(cy - pencil_points[move_pencil_point_n][1]) < 3:
                    laser_point_stable_n += 1
                else:
                    laser_point_stable_n = 0
                if laser_point_stable_n > 50:
                    # 修改这里以使用正确的 degree_state 方法
                    laser_on_pencil_servo_value.append([servo_rotation.degree_state(), servo_pitch.degree_state()])
                    print(f"记录第 {len(laser_on_pencil_servo_value)} 个角度：{servo_rotation.degree_state():.2f}, {servo_pitch.degree_state():.2f}")
                    laser_calibration_enter_mode = False
                    move_pencil_step_n = 0
                    move_pencil_point_n += 1
                    laser_point_stable_n = 0
                    led.toggle()
                    sleep(0.2)
        else:
            print("❌ 未检测到激光点")  # 调试信息
        time.sleep_ms(50)  # 小延时，避免 CPU 占用过高

# ==================== 按钮控制状态切换 ====================
def button_control():
    global function_running_num
    global _last_button_func, _last_button_reset, _last_button_pause
    global _last_press_time

    current_time = time.ticks_ms()

    # === 功能切换按钮 (P5) ===
    btn_val = button_func.value()
    if btn_val == 0 and _last_button_func == 1:
        # 检测到上升沿 → 按钮被按下
        if time.ticks_diff(current_time, _last_press_time) > DEBOUNCE_MS:
            _last_press_time = current_time
            function_running_num = (function_running_num + 1) % 6
            print(f"🔧 功能切换至：{function_running_num}")
            led.on()
            time.sleep_ms(100)
            led.off()
        # 等待按钮释放（防重复触发）
        while button_func.value() == 0:
            time.sleep_ms(10)
    _last_button_func = btn_val

    # === 复位按钮 (P6) ===
    btn_val_rst = button_reset.value()
    if btn_val_rst == 0 and _last_button_reset == 1:
        if time.ticks_diff(current_time, _last_press_time) > DEBOUNCE_MS:
            _last_press_time = current_time
            print("🔄 复位：激光回到最后一个校准点")
            if laser_on_pencil_servo_value:
                ro, pi = laser_on_pencil_servo_value[-1]
                laser_move_by_degress(ro, pi)
        while button_reset.value() == 0:
            time.sleep_ms(10)
    _last_button_reset = btn_val_rst

    # === 暂停按钮 (P7) ===
    btn_val_pau = button_pause.value()
    if btn_val_pau == 1 and _last_button_pause == 0:
        print("⏸️ 暂停中...")
        while button_pause.value() == 1:
            time.sleep_ms(10)
        print("▶️ 继续运行")
    _last_button_pause = btn_val_pau



# ==================== 沿铅笔路径移动 ====================
def move_follow_pencil_close_loop():
    global laser_threshold, pencil_points

    print("开始沿铅笔路径移动...")

    move_pencil_step_tot = 80
    move_pencil_point_n = 0
    move_pencil_step_n = 0

    while function_running_num == 3:
        clock.tick()
        img = sensor.snapshot()
        blobs = img.find_blobs(laser_threshold)
        if blobs:
            cx, cy = blobs[0].cx(), blobs[0].cy()
            img.draw_cross(cx, cy, color=(0, 0, 0))

            if move_pencil_point_n == 3:
                x = (pencil_points[0][0] - pencil_points[3][0]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[3][0]
                y = (pencil_points[0][1] - pencil_points[3][1]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[3][1]
            else:
                x = (pencil_points[move_pencil_point_n + 1][0] - pencil_points[move_pencil_point_n][0]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[move_pencil_point_n][0]
                y = (pencil_points[move_pencil_point_n + 1][1] - pencil_points[move_pencil_point_n][1]) / move_pencil_step_tot * move_pencil_step_n + pencil_points[move_pencil_point_n][1]

            laser_move_to_traget_close_loop(x, y, cx, cy)
            move_pencil_step_n += 1
            if move_pencil_step_n > move_pencil_step_tot:
                move_pencil_step_n = 0
                move_pencil_point_n += 1
                if move_pencil_point_n > 3:
                    move_pencil_point_n = 0
        print(f"FPS: {clock.fps():.2f}")



# ==================== 插值移动 ====================
def servo_degress_points_to_move(points, step_tot=100, step_time=0.02):
    point_n = 0
    step_n = 0
    last_points_num = len(points) - 1

    while True:
        if point_n == last_points_num:
            ro = (points[0][0] - points[last_points_num][0]) / step_tot * step_n + points[last_points_num][0]
            pi = (points[0][1] - points[last_points_num][1]) / step_tot * step_n + points[last_points_num][1]
        else:
            ro = (points[point_n + 1][0] - points[point_n][0]) / step_tot * step_n + points[point_n][0]
            pi = (points[point_n + 1][1] - points[point_n][1]) / step_tot * step_n + points[point_n][1]

        laser_move_by_degress(ro, pi)
        step_n += 1
        if step_n > step_tot:
            step_n = 0
            point_n += 1
            if point_n > last_points_num:
                point_n = 0
        sleep(step_time)


# ==================== 识别A4纸黑框 ====================
def detect_black_line():
    global pencil_points, taruge_rect_in_QQVGA

    print("开始识别A4纸黑框，请确保黑框清晰可见...")

    sensor.reset()
    sensor.set_pixformat(sensor.RGB565)
    sensor.set_framesize(sensor.QQVGA)  # 160x120
    sensor.set_vflip(True)
    sensor.set_hmirror(True)
    sensor.set_brightness(0)
    sensor.set_contrast(3)
    sensor.set_auto_gain(False, gain_db=5)
    sensor.set_auto_exposure(False, 800)

    # 缩放铅笔点到 QQVGA 尺寸
    pencil_points_in_QQVGA = []
    for n in range(4):
        px = round(pencil_points[n][0] * 0.5)
        py = round(pencil_points[n][1] * 0.5)
        pencil_points_in_QQVGA.append([px, py])
        print(f"QQVGA 铅笔点 {n}: ({px}, {py})")

    laser_move_by_degress(90, 100)  # 激光移出视野
    sleep(0.5)

    last_rect = [[0,0],[0,0],[0,0],[0,0]]
    matching_counts = 0
    max_attempts = 0

    while True:
        img = sensor.snapshot()
        # 透视校正：使用铅笔框作为参考
        img.rotation_corr(corners=pencil_points_in_QQVGA)
        # 放大显示
        img.draw_image(img, 0, 0, x_size=120, y_size=120)
        img.draw_rectangle(120, 0, 40, 120, color=(0,0,0), fill=True)
        # 增强黑线
        img.midpoint(1, bias=0.9, threshold=True, offset=5, invert=True)

        rects = img.find_rects(threshold=10000)  # 设置最小面积阈值，避免误检
        if rects:
            r = max(rects, key=lambda r: r.rect()[2] * r.rect()[3])  # 取最大矩形
            corners = r.corners()
            img.draw_rectangle(r.rect(), color=(255, 0, 0))
            for p in corners:
                img.draw_circle(p[0], p[1], 5, color=(0, 255, 0))

            # 判断是否稳定
            stable = True
            for i in range(4):
                for j in range(2):
                    if abs(corners[i][j] - last_rect[i][j]) >= 3:
                        stable = False
                        break
                if not stable:
                    break

            if stable:
                matching_counts += 1
            else:
                matching_counts = 0
                last_rect = corners

            if matching_counts > 100:  # 降低阈值，加快响应
                taruge_rect_in_QQVGA = corners
                print("✅ 黑框识别成功！")
                led.on()
                sleep(0.5)
                led.off()
                return  # 成功退出
        else:
            matching_counts = 0
            print("🔍 未检测到黑框...")

        max_attempts += 1
        if max_attempts > 300:
            print("❌ 超时：未识别到黑框，请检查环境光线或黑框清晰度。")
            led.off()
            for _ in range(3):
                led.on()
                sleep(0.2)
                led.off()
                sleep(0.2)
            return
        sleep(0.05)

# ==================== 闭环追踪A4黑框 ====================
def follow_black_line_close_loop():
    global taruge_rect_in_QQVGA, function_running_num

    if not taruge_rect_in_QQVGA:
        print("❌ 未识别黑框，无法开始追踪！")
        return

    print("开始沿A4黑框移动...")

    # 将 QQVGA 坐标还原并缩放到 QVGA (320x240)
    taruge_rect = []
    zoom_offset = 2
    for i in range(3, -1, -1):  # 逆序 + 缩放
        x = round(taruge_rect_in_QQVGA[i][0] * 2)
        y = round(taruge_rect_in_QQVGA[i][1] * 2)
        taruge_rect.append([x, y])

    # 手动补偿（因识别偏大）
    taruge_rect[0][0] += zoom_offset
    taruge_rect[0][1] += zoom_offset
    taruge_rect[1][0] -= zoom_offset
    taruge_rect[1][1] += zoom_offset
    taruge_rect[2][0] -= zoom_offset
    taruge_rect[2][1] -= zoom_offset
    taruge_rect[3][0] += zoom_offset
    taruge_rect[3][1] -= zoom_offset

    move_step_total = 100
    point_n = 0
    step_n = 0

    # 恢复摄像头设置
    sensor_set_QVGA_dark()

    while function_running_num == 5:
        clock.tick()
        img = sensor.snapshot()
        blobs = img.find_blobs(laser_threshold)
        if blobs:
            cx, cy = blobs[0].cx(), blobs[0].cy()
            img.draw_cross(cx, cy, color=(0, 0, 0))

            # 插值目标点
            if point_n == 3:
                x = (taruge_rect[0][0] - taruge_rect[3][0]) / move_step_total * step_n + taruge_rect[3][0]
                y = (taruge_rect[0][1] - taruge_rect[3][1]) / move_step_total * step_n + taruge_rect[3][1]
            else:
                x = (taruge_rect[point_n+1][0] - taruge_rect[point_n][0]) / move_step_total * step_n + taruge_rect[point_n][0]
                y = (taruge_rect[point_n+1][1] - taruge_rect[point_n][1]) / move_step_total * step_n + taruge_rect[point_n][1]

            laser_move_to_traget_close_loop(x, y, cx, cy)
            step_n += 1
            if step_n > move_step_total:
                step_n = 0
                point_n += 1
                if point_n > 3:
                    point_n = 0

        # 检查按钮状态（复用之前的 button_control 函数）
        # 注意：不要阻塞，只读一次
        button_func = Pin("P5", Pin.IN, Pin.PULL_UP)
        button_pause = Pin("P7", Pin.IN, Pin.PULL_UP)

        if not button_func.value():
            sleep(0.05)
            if not button_func.value():
                function_running_num = (function_running_num + 1) % 6
                print(f"🔄 功能切换至: {function_running_num}")
                while not button_func.value():
                    pass

        if not button_pause.value():
            sleep(0.05)
            if button_pause.value():
                print("⏸️ 暂停中...")
                while not button_pause.value():
                    pass
                print("▶️ 继续运行")

        print(f"FPS: {clock.fps():.2f}")

# ==================== 主循环（状态机）====================
# 全局变量（需在前面定义）


# 功能说明：
# 0: 待机（LED闪烁）
# 1: 无功能（可跳过）
# 2: 校准摄像头 + 激光
# 3: 沿铅笔框移动
# 4: 识别A4黑框
# 5: 沿A4黑框移动

while True:
    # 按钮控制（非阻塞）
    button_control()  # 调用前面定义的按钮函数

    # 状态机调度
    if function_running_num == 2:
        print("🔧 执行：摄像头与激光校准")
        cam_calibration()
        laser_calibration()
        function_running_num = 0  # 回到待机

    elif function_running_num == 3:
        print("🖊️ 执行：沿铅笔路径移动")
        move_follow_pencil_close_loop()

    elif function_running_num == 4:
        print("📄 执行：识别A4纸黑框")
        detect_black_line()
        if taruge_rect_in_QQVGA:  # 识别成功
            function_running_num = 5
            follow_black_line_close_loop()
        else:
            function_running_num = 0  # 失败则返回待机

    elif function_running_num == 5:
        print("🖋️ 执行：沿A4黑框移动")
        follow_black_line_close_loop()

    else:
        # 待机状态：LED 慢闪
        led.toggle()
        sleep(0.5)

    sleep(0.01)  # 防止 CPU 占用过高
