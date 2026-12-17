# DS-Sentinel 审查报告 DSSENT-20261217-171423

- 生成时间：2026-12-17T17:14:23.649664+08:00
- 目标工程：case1-跨压直连(构建记录)
- 结论：**3 个发现**（错误 3 / 警告 0）

## 1. 🔴 错误 [VD-001] 上拉电阻跨电压域：GPIO_SIG2_5V 经 R7 上拉到 USB_5V(5V)，但网络上存在3.3V域引脚

**描述**：网络 GPIO_SIG2_5V 上连接着3.3V域引脚 U2.2(PC13-TAMPER-RTC)；同网络经上拉电阻 R7 的另一端接到 USB_5V（5V域）。上拉到5V会使该网络电平达5V，超出3.3V器件IO上限（VCC+0.3V）。

**涉事器件**：R7, U2
**涉事引脚**：U2.2
**涉事网络**：GPIO_SIG2_5V, USB_5V

**手册依据**：ST STM32F103xx Datasheet DS5319 Rev 17, Table 5 / Table 'Absolute maximum ratings'

**修复建议**：将上拉电阻 R7 改接 VCC_3V3（3.3V域）；若必须开漏5V场景，改用电平转换或FT引脚。

## 2. 🔴 错误 [VD-001] 上拉电阻跨电压域：GPIO_SIG_5V 经 R6 上拉到 USB_5V(5V)，但网络上存在3.3V域引脚

**描述**：网络 GPIO_SIG_5V 上连接着3.3V域引脚 U2.18(PB0)；同网络经上拉电阻 R6 的另一端接到 USB_5V（5V域）。上拉到5V会使该网络电平达5V，超出3.3V器件IO上限（VCC+0.3V）。

**涉事器件**：R6, U2
**涉事引脚**：U2.18
**涉事网络**：GPIO_SIG_5V, USB_5V

**手册依据**：ST STM32F103xx Datasheet DS5319 Rev 17, Table 5 / Table 'Absolute maximum ratings'

**修复建议**：将上拉电阻 R6 改接 VCC_3V3（3.3V域）；若必须开漏5V场景，改用电平转换或FT引脚。

## 3. 🔴 错误 [VD-001] 上拉电阻跨电压域：I2C_SCL 经 R5 上拉到 USB_5V(5V)，但网络上存在3.3V域引脚

**描述**：网络 I2C_SCL 上连接着3.3V域引脚 U2.42(PB6), U3.1(SCL)；同网络经上拉电阻 R5 的另一端接到 USB_5V（5V域）。上拉到5V会使该网络电平达5V，超出3.3V器件IO上限（VCC+0.3V）。

**涉事器件**：R5, U2, U3
**涉事引脚**：U2.42, U3.1
**涉事网络**：I2C_SCL, USB_5V

**手册依据**：ST STM32F103xx Datasheet DS5319 Rev 17, Table 5 / Table 'Absolute maximum ratings'

**修复建议**：将上拉电阻 R5 改接 VCC_3V3（3.3V域）；若必须开漏5V场景，改用电平转换或FT引脚。
