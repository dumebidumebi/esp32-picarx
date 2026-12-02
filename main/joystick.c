// This is our own header file. It describes the public joystick functions.
#include "joystick.h"

// Lets us read analog voltages with the ESP32 ADC.
#include "esp_adc/adc_oneshot.h"

// GPIO34 is ADC1 channel 6. It reads the joystick's X output.
#define JOYSTICK_X_CHANNEL ADC_CHANNEL_6  // GPIO34

// GPIO35 is ADC1 channel 7. It reads the joystick's Y output.
#define JOYSTICK_Y_CHANNEL ADC_CHANNEL_7  // GPIO35

// ESP-IDF gives us this handle when the ADC is created.
// We use the handle later when we want to read an ADC channel.
static adc_oneshot_unit_handle_t adc_handle;

// Set up all hardware needed by the joystick.
esp_err_t joystick_init(void)
{
    // Describe which ADC unit we want to use.
    adc_oneshot_unit_init_cfg_t unit_config = {
        // Both joystick axes use ADC unit 1.
        .unit_id = ADC_UNIT_1,
    };

    // Create ADC unit 1.
    // &unit_config passes the address of our settings into the function.
    // &adc_handle lets the function save the new handle for us.
    esp_err_t result = adc_oneshot_new_unit(&unit_config, &adc_handle);

    // Stop and return the error if the ADC could not be created.
    if (result != ESP_OK) return result;

    // Describe how both joystick ADC channels should work.
    adc_oneshot_chan_cfg_t channel_config = {
        // Use the larger input range supported by this ADC setting.
        .atten = ADC_ATTEN_DB_12,

        // Let ESP-IDF choose the normal ADC bit width for this ESP32.
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };

    // Apply the channel settings to the X axis.
    result = adc_oneshot_config_channel(adc_handle, JOYSTICK_X_CHANNEL,
                                        &channel_config);

    // Stop if the X channel could not be configured.
    if (result != ESP_OK) return result;

    // Apply the same channel settings to the Y axis.
    result = adc_oneshot_config_channel(adc_handle, JOYSTICK_Y_CHANNEL,
                                        &channel_config);

    return result;
}

// Read both joystick axes.
// The pointer lets this function write into the caller's structure.
esp_err_t joystick_read(joystick_reading_t *reading)
{
    // A NULL pointer does not point to a real structure, so reject it safely.
    if (reading == NULL) return ESP_ERR_INVALID_ARG;

    // Read the X voltage and save the raw ADC number in reading->raw_x.
    esp_err_t result = adc_oneshot_read(adc_handle, JOYSTICK_X_CHANNEL,
                                        &reading->raw_x);

    // Do not continue if the X read failed.
    if (result != ESP_OK) return result;

    // Read the Y voltage and save the raw ADC number in reading->raw_y.
    result = adc_oneshot_read(adc_handle, JOYSTICK_Y_CHANNEL,
                              &reading->raw_y);

    // Do not continue if the Y read failed.
    if (result != ESP_OK) return result;

    // Tell the caller that every joystick value was read successfully.
    return ESP_OK;
}

// Convert one joystick sample into a word for the LCD and network packet.
const char *joystick_get_direction(const joystick_reading_t *reading)
{
    // Reject a bad pointer safely.
    if (reading == NULL) return "UNKNOWN";

    // Check Y first for forward and backward movement.
    if (reading->raw_y > 2800) return "UP";
    if (reading->raw_y < 1300) return "DOWN";

    // Then check X for left and right movement.
    if (reading->raw_x < 1300) return "LEFT";
    if (reading->raw_x > 2800) return "RIGHT";

    // Values inside the dead zone mean the joystick is centered.
    return "CENTER";
}
