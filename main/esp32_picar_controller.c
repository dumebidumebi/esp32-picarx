// Gives us ESP-IDF error codes and ESP_ERROR_CHECK().
#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "joystick.h"
#include "wifi_udp.h"

static const char *TAG = "controller";
static QueueHandle_t udp_queue;

// Read the joystick repeatedly and publish only the newest sample.
static void joystick_task(void *argument)
{
    joystick_reading_t reading;

    while (1) {
        esp_err_t result = joystick_read(&reading);

        if (result == ESP_OK) {
            xQueueOverwrite(udp_queue, &reading);
            ESP_LOGI(TAG, "X:%4d Y:%4d", reading.raw_x, reading.raw_y);
        } else {
            ESP_LOGE(TAG, "Joystick read failed: %s", esp_err_to_name(result));
        }

        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

// ESP-IDF starts our application here after the ESP32 boots.
void app_main(void)
{
    ESP_ERROR_CHECK(joystick_init());

    udp_queue = xQueueCreate(1, sizeof(joystick_reading_t));
    if (udp_queue == NULL) {
        ESP_LOGE(TAG, "Could not create joystick queue");
        return;
    }

    xTaskCreate(joystick_task, "joystick_task", 3072, NULL, 5, NULL);
    xTaskCreate(wifi_udp_task, "wifi_udp_task", 6144,
                (void *)udp_queue, 4, NULL);
}
