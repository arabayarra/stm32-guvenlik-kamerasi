/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Akıllı Güvenlik Kamerası - STM32 tarafı
  *                   Kart: NUCLEO-G491RE (STM32G491RET6), STM32CubeIDE + HAL
  ******************************************************************************
  * Kullanılan donanım (ek parça gerekmez):
  *   LD2  yeşil LED  (PA5)   : sistem durumu / alarm göstergesi
  *   B1   mavi buton (PC13)  : sistemi kur / devre dışı bırak
  *   LPUART1 (PA2/PA3)       : ST-LINK sanal COM portu, 115200 8N1
  *
  * LED davranışı:
  *   DEVRE DIŞI : sönük
  *   KURULU     : saniyede bir kısa yanar (nabız)
  *   ALARM      : 3 sn boyunca hızlı yanıp söner
  *
  * Komutlar (PC -> STM32) : PING, ARM, DISARM, ALARM, STATUS
  * Mesajlar (STM32 -> PC) : READY, PONG, STATE:ARMED, STATE:DISARMED,
  *                          BTN, ALARM:OK, ERR:<komut>
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <string.h>
#include <ctype.h>
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */
typedef enum
{
  DURUM_DEVRE_DISI = 0,
  DURUM_KURULU,
  DURUM_ALARM
} SistemDurumu;
/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define ALARM_SURESI_MS   3000U
#define DEBOUNCE_MS       50U
#define RX_TAMPON_BOYUT   64U
#define KOMUT_MAX         32U
/* USER CODE END PD */

/* Private variables ---------------------------------------------------------*/
UART_HandleTypeDef hlpuart1;

/* USER CODE BEGIN PV */
static volatile uint8_t rxTampon[RX_TAMPON_BOYUT];   /* kesmeden doldurulan halka tampon */
static volatile uint16_t rxYaz = 0;
static uint16_t rxOku = 0;
static uint8_t rxBayt;

static char komut[KOMUT_MAX];
static uint8_t komutUzunluk = 0;

static SistemDurumu durum = DURUM_DEVRE_DISI;
static uint32_t alarmBaslangic = 0;

static GPIO_PinState butonBosSeviye;
static GPIO_PinState butonOnceki;
static uint32_t butonZaman = 0;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_LPUART1_UART_Init(void);
/* USER CODE BEGIN PFP */
static void SatirGonder(const char *s);
static void DurumGonder(void);
static void KomutIsle(char *k);
static void SeriOku(void);
static void ButonKontrol(void);
static void LedGuncelle(void);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* Bir satırı sonuna "\r\n" ekleyerek bilgisayara gönderir */
static void SatirGonder(const char *s)
{
  HAL_UART_Transmit(&hlpuart1, (const uint8_t *)s, (uint16_t)strlen(s), 100);
  HAL_UART_Transmit(&hlpuart1, (const uint8_t *)"\r\n", 2, 100);
}

static void DurumGonder(void)
{
  SatirGonder(durum == DURUM_DEVRE_DISI ? "STATE:DISARMED" : "STATE:ARMED");
}

/* Bilgisayardan gelen tek bir komut satırını işler */
static void KomutIsle(char *k)
{
  for (char *p = k; *p; p++)
  {
    *p = (char)toupper((unsigned char)*p);
  }

  if (strcmp(k, "PING") == 0)
  {
    SatirGonder("PONG");
  }
  else if (strcmp(k, "ARM") == 0)
  {
    durum = DURUM_KURULU;
    DurumGonder();
  }
  else if (strcmp(k, "DISARM") == 0)
  {
    durum = DURUM_DEVRE_DISI;
    DurumGonder();
  }
  else if (strcmp(k, "ALARM") == 0)
  {
    if (durum != DURUM_DEVRE_DISI)
    {
      durum = DURUM_ALARM;
      alarmBaslangic = HAL_GetTick();
    }
    SatirGonder("ALARM:OK");
  }
  else if (strcmp(k, "STATUS") == 0)
  {
    DurumGonder();
  }
  else
  {
    HAL_UART_Transmit(&hlpuart1, (const uint8_t *)"ERR:", 4, 100);
    SatirGonder(k);
  }
}

/* Halka tampondaki baytları satırlara ayırır */
static void SeriOku(void)
{
  while (rxOku != rxYaz)
  {
    char c = (char)rxTampon[rxOku];
    rxOku = (uint16_t)((rxOku + 1U) % RX_TAMPON_BOYUT);

    if (c == '\n' || c == '\r')
    {
      if (komutUzunluk > 0U)
      {
        komut[komutUzunluk] = '\0';
        KomutIsle(komut);
        komutUzunluk = 0;
      }
    }
    else if (c >= ' ' && c <= '~' && komutUzunluk < (KOMUT_MAX - 1U))
    {
      /* sadece yazdırılabilir karakterler: port açılışındaki çöp baytlar atlanır */
      komut[komutUzunluk++] = c;
    }
  }
}

/* Mavi buton: debounce'lu, her basışta sistemi kurar / çözer */
static void ButonKontrol(void)
{
  GPIO_PinState okunan = HAL_GPIO_ReadPin(B1_GPIO_Port, B1_Pin);
  if (okunan != butonOnceki && (HAL_GetTick() - butonZaman) > DEBOUNCE_MS)
  {
    butonZaman = HAL_GetTick();
    butonOnceki = okunan;
    if (okunan != butonBosSeviye)      /* basıldı (bırakma değil) */
    {
      durum = (durum == DURUM_DEVRE_DISI) ? DURUM_KURULU : DURUM_DEVRE_DISI;
      SatirGonder("BTN");
      DurumGonder();
    }
  }
}

/* Duruma göre LED'i yakar / söndürür (bloklamadan) */
static void LedGuncelle(void)
{
  uint32_t t = HAL_GetTick();
  GPIO_PinState led = GPIO_PIN_RESET;

  switch (durum)
  {
    case DURUM_KURULU:
      led = ((t % 1000U) < 80U) ? GPIO_PIN_SET : GPIO_PIN_RESET;   /* nabız */
      break;
    case DURUM_ALARM:
      led = (((t / 60U) % 2U) != 0U) ? GPIO_PIN_SET : GPIO_PIN_RESET; /* ~8 Hz */
      if ((t - alarmBaslangic) > ALARM_SURESI_MS)
      {
        durum = DURUM_KURULU;
      }
      break;
    default:
      break;
  }
  HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, led);
}

/* Her bayt geldiğinde HAL bu fonksiyonu çağırır (kesme içinde) */
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
  if (huart->Instance == LPUART1)
  {
    uint16_t sonraki = (uint16_t)((rxYaz + 1U) % RX_TAMPON_BOYUT);
    if (sonraki != rxOku)
    {
      rxTampon[rxYaz] = rxBayt;
      rxYaz = sonraki;
    }
    HAL_UART_Receive_IT(&hlpuart1, &rxBayt, 1);
  }
}

/* Hata olursa (ör. taşma) almaya yeniden başla */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
  if (huart->Instance == LPUART1)
  {
    HAL_UART_Receive_IT(&hlpuart1, &rxBayt, 1);
  }
}
/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{
  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  MX_GPIO_Init();
  MX_LPUART1_UART_Init();

  /* USER CODE BEGIN 2 */
  butonBosSeviye = HAL_GPIO_ReadPin(B1_GPIO_Port, B1_Pin);
  butonOnceki = butonBosSeviye;

  /* Açılış: LED 3 kez yanıp söner -> kart çalışıyor */
  for (int i = 0; i < 3; i++)
  {
    HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_SET);
    HAL_Delay(100);
    HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
    HAL_Delay(100);
  }

  HAL_UART_Receive_IT(&hlpuart1, &rxBayt, 1);
  SatirGonder("READY");
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
    SeriOku();
    ButonKontrol();
    LedGuncelle();
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration: HSI 16 MHz -> PLL -> 170 MHz
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST);

  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSI;
  RCC_OscInitStruct.PLL.PLLM = RCC_PLLM_DIV4;
  RCC_OscInitStruct.PLL.PLLN = 85;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;
  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;
  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV2;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK
                              | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_4) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief LPUART1 Initialization Function (115200 8N1)
  */
static void MX_LPUART1_UART_Init(void)
{
  hlpuart1.Instance = LPUART1;
  hlpuart1.Init.BaudRate = 115200;
  hlpuart1.Init.WordLength = UART_WORDLENGTH_8B;
  hlpuart1.Init.StopBits = UART_STOPBITS_1;
  hlpuart1.Init.Parity = UART_PARITY_NONE;
  hlpuart1.Init.Mode = UART_MODE_TX_RX;
  hlpuart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  hlpuart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  hlpuart1.Init.ClockPrescaler = UART_PRESCALER_DIV1;
  hlpuart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&hlpuart1) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_SetTxFifoThreshold(&hlpuart1, UART_TXFIFO_THRESHOLD_1_8) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_SetRxFifoThreshold(&hlpuart1, UART_RXFIFO_THRESHOLD_1_8) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_DisableFifoMode(&hlpuart1) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief GPIO Initialization Function: LD2 (PA5) çıkış, B1 (PC13) giriş
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};

  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOF_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);

  GPIO_InitStruct.Pin = B1_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(B1_GPIO_Port, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = LD2_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LD2_GPIO_Port, &GPIO_InitStruct);
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}

#ifdef  USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
  (void)file;
  (void)line;
}
#endif /* USE_FULL_ASSERT */
