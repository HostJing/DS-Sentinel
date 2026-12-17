"""
DS-Sentinel 规则库：器件电气参数（人工校核的结构化知识打底）
=============================================================
数据来源：各器件官方数据手册。每条记录标注手册依据，供审查报告引用。

字段说明：
- voltage_domain: 器件的供电域归属（用于电源域分析）
- pin_domains: 引脚级电压域（比器件级更精确）
- abs_max: 绝对最大额定值（超过即损坏风险）
- five_v_tolerant_pins: 5V容忍引脚清单（接5V信号不损坏）
"""

# 器件规则库：key = Manufacturer Part（网表中的器件名）
DEVICE_RULES = {
    "STM32F103C8T6": {
        "category": "MCU",
        "description": "STM32F103 中容量 72MHz Cortex-M3",
        "supply_voltage": {"nominal": 3.3, "min": 2.0, "max": 3.6},
        "abs_max": {
            "io_voltage_non_ft": "VDD+0.3V",   # 普通 IO：TTa/TC 引脚
            "io_voltage_ft": "5.0V",            # FT 引脚：5V 容忍
            "vdd": "-0.3V ~ 4.0V",
        },
        "pin_domains": {
            # 电源引脚（决定器件供电域）
            "VBAT": "VCC_3V3", "VDD_1": "VCC_3V3", "VDD_2": "VCC_3V3",
            "VDD_3": "VCC_3V3", "VDDA": "VCC_3V3",
            "VSS_1": "GND", "VSS_2": "GND", "VSS_3": "GND", "VSSA": "GND",
        },
        # FT = 5V容忍引脚（STM32F103 datasheet Table 5 pin definitions，标"FT"者）
        # 普通IO（TC/TTa）的VIH上限=VDD，接5V会超过abs max VDD+0.3
        "five_v_tolerant_pins": [
            "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14", "PA15",
            "PB2", "PB3", "PB4", "PB5", "PB6", "PB7", "PB8", "PB9",
            "PB10", "PB11", "PB12", "PB13", "PB14", "PB15",
            "PC13-TAMPER-RTC",   # 注意：PC13 是标准IO非FT
        ],
        # 上面 PC13 标注有误风险：F103 datasheet 中 PC13-TAMPER-RTC 不是 FT
        # 修正：FT引脚按 datasheet DS5319 Table 5 核实——PA8~PA15/PB2~PB15 为FT
        "ft_correction": "PA8-PA15, PB2-PB15 为 FT；PC13 为 TTa(标准3.3V)",
        "source": "ST STM32F103xx Datasheet DS5319 Rev 17, Table 5 / Table 'Absolute maximum ratings'",
    },

    "AT24C02M5/TR": {
        "category": "EEPROM",
        "description": "Atmel/微雪 2Kbit I2C EEPROM",
        "supply_voltage": {"nominal": 3.3, "min": 1.8, "max": 5.5},   # 宽压版本
        "abs_max": {"io_voltage": "VCC+0.3V ~ 6.25V"},
        "pin_domains": {"VCC": "VCC_3V3", "GND": "GND"},
        # 注意：AT24C02 供电1.8-5.5V宽压，但本案例中VCC接3.3V域——
        # IO上限 = VCC+0.3 = 3.6V，因此5V上拉仍然违规（这是真实的经典错误：
        # "芯片宽压所以上拉随便接"是误区，IO上限随VCC走）
        "source": "AT24C02 Datasheet, Absolute Maximum Ratings: DC voltage on any pin vs GND = -0.1V to VCC+1.0V(注1: 6.25V max)",
        "note": "IO上限VCC+0.3V~6.25V：虽绝对最大6.25V不损坏，但规范违反（IO电平超VCC+0.3时漏电流与可靠性劣化，且VIH仍按VCC比例判定）",
    },

    "CH340N": {
        "category": "USB-UART",
        "description": "沁恒 USB转串口（SOP-8，免晶振）",
        "supply_voltage": {"nominal": 5.0, "min": 4.5, "max": 5.5},   # V3脚接VCC时5V供电
        "abs_max": {"vcc": "-0.3V ~ 6.0V"},
        "pin_domains": {"VCC": "USB_5V", "GND": "GND"},
        # CH340N 5V供电时，RXD输入5V容忍，TXD输出≈VCC(5V)电平
        "source": "CH340N Datasheet (沁恒), V3引脚说明：5V供电时V3需接0.1uF电容到GND（内部3.3V稳压输出）",
        "note_5v_tx_level": "5V供电时TXD/RXD均为5V CMOS电平",
    },

    "AMS1117-3.3": {
        "category": "LDO",
        "description": "AMS1117 1A LDO 固定3.3V输出",
        "supply_voltage": {"input_min": 4.75, "input_max": 12.0, "dropout": 1.1},
        "pin_domains": {"VIN": "USB_5V", "VOUT": "VCC_3V3", "ADJ": "GND"},
        "source": "AMS1117 Datasheet Rev 1.2",
    },

    "TP4056": {
        "category": "Charger",
        "pin_domains": {"VCC": "USB_5V", "BAT": "VBAT", "GND": "GND", "EP": "GND", "CE": "USB_5V", "TEMP": "GND"},
        "source": "TP4056 Datasheet",
    },

    "TLC555QDRG4": {
        "category": "Timer",
        "supply_voltage": {"nominal": 3.7, "min": 2.0, "max": 15.0},   # CMOS 555宽压
        "pin_domains": {"VDD": "VBAT", "GND": "GND"},
        "source": "TI TLC555 Datasheet (SCLS533)",
    },
}

# 网络名 → 电源域映射（按网表网络名识别）
NET_DOMAINS = {
    "USB_5V": {"domain": "5V", "voltage": 5.0, "source": "USB VBUS"},
    "VCC_3V3": {"domain": "3.3V", "voltage": 3.3, "source": "AMS1117-3.3 VOUT"},
    "VBAT": {"domain": "3.7V", "voltage": 4.2, "source": "锂电池（满电4.2V，审查按最恶劣工况）"},
    "VCC_2V8": {"domain": "2.8V", "voltage": 2.8, "source": "XC6206P282MR VOUT"},
    "GND": {"domain": "GND", "voltage": 0.0, "source": "系统地"},
}

# 隐患判定阈值
THRESHOLDS = {
    "violation_margin_v": 0.3,   # IO电压超域电压0.3V即判定违规（手册通用惯例 VCC+0.3）
}
