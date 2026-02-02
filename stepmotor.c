#include "stm32f10x.h"

// 电机参数
#define STEP_PER_REVOLUTION 3200      // 一圈脉冲数 (1.8° + 16细分)
#define MOTOR_DEGREES 360             // 一圈360度
#define STEP_DELAY_US 5               // 微秒级脉冲周期（控制速度）

// 引脚定义
#define EN_PIN GPIO_Pin_5
#define DIR_PIN GPIO_Pin_7
#define STEP_PIN GPIO_Pin_6
#define MOTOR_PORT GPIOA

// 当前角度（全局变量）
int CurrentAngle = 0;

// 延时函数（微秒级）
void Delay_us(uint32_t us) {
    us *= 72;  // 假设系统时钟为72MHz
    while (us--) {
        __NOP();
    }
}

// 控制步进电机旋转到指定角度
void RotateToAngle(int targetAngle) {
    int delta = targetAngle - CurrentAngle;

    // 判断是否需要旋转
    if (delta == 0) return;

    // 确定方向（正负）
    int direction = (delta > 0) ? 1 : -1;

    // 计算最小路径
    if (abs(delta) > 180) {
        direction *= -1;
        if (delta > 0) delta = 360 - delta;
        else delta = -(360 + delta);
    }

    // 计算所需脉冲数
    uint32_t steps = abs(delta) * STEP_PER_REVOLUTION / MOTOR_DEGREES;

    // 设置方向
    GPIO_WriteBit(MOTOR_PORT, DIR_PIN, (direction > 0) ? Bit_SET : Bit_RESET);

    // 使能电机（低电平有效）
    GPIO_WriteBit(MOTOR_PORT, EN_PIN, Bit_RESET);

    // 发送脉冲
    for (uint32_t i = 0; i < steps; i++) {
        GPIO_WriteBit(MOTOR_PORT, STEP_PIN, Bit_SET);
        Delay_us(STEP_DELAY_US);
        GPIO_WriteBit(MOTOR_PORT, STEP_PIN, Bit_RESET);
        Delay_us(STEP_DELAY_US);
    }

    // 更新当前角度
    CurrentAngle = targetAngle;

    // 可选：失能电机
    // GPIO_WriteBit(MOTOR_PORT, EN_PIN, Bit_SET);
}

int main(void) {
    // 初始化系统时钟
    SystemInit();

    // 配置GPIO
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

    GPIO_InitTypeDef GPIO_InitStruct;

    // 配置EN、DIR、STEP为推挽输出
    GPIO_InitStruct.GPIO_Pin = EN_PIN | DIR_PIN | STEP_PIN;
    GPIO_InitStruct.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_InitStruct.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &GPIO_InitStruct);

    // 电机默认失能（高电平）
    GPIO_WriteBit(GPIOA, EN_PIN, Bit_SET);

    // 示例：旋转到 -60°
    RotateToAngle(-60);

    // 示例：旋转到 +60°
    RotateToAngle(60);

    while (1) {
        // 主循环
    }
}