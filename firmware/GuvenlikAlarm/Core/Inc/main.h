/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Akıllı Güvenlik Kamerası - STM32 tarafı (NUCLEO-G491RE)
  ******************************************************************************
  */
/* USER CODE END Header */

#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32g4xx_hal.h"

void Error_Handler(void);

/* Kart üzerindeki pinler (CubeMX etiketleri) */
#define B1_Pin              GPIO_PIN_13
#define B1_GPIO_Port        GPIOC
#define LPUART1_TX_Pin      GPIO_PIN_2
#define LPUART1_TX_GPIO_Port GPIOA
#define LPUART1_RX_Pin      GPIO_PIN_3
#define LPUART1_RX_GPIO_Port GPIOA
#define LD2_Pin             GPIO_PIN_5
#define LD2_GPIO_Port       GPIOA

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
