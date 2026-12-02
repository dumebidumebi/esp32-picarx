# ESP32 to Raspberry Pi Fusion HAT Controller

The ESP32 sends live joystick readings to the Raspberry Pi as JSON over UDP port 3333. The Pi validates and converts those packets into commands for the Fusion HAT. Steering is connected to P0, the left motor to M0, and the right motor to M1.

Safety behavior:

- The receiver starts in dry-run mode unless `--arm` is supplied.
- Center the joystick to command zero movement.
- Motor output starts capped at 20 percent.
- Missing UDP packets stop both motors after 350 milliseconds.
- Ctrl+C and normal termination stop both motors and center steering.

## 1. Find the Raspberry Pi IP address

Run this inside the existing SSH session:

```bash
hostname -I | awk '{print $1}'
```

Keep the first IPv4 address that is printed.

## 2. Configure the ESP32 locally

Edit `main/network_config.h` on the Mac and replace the three placeholder values:

```c
#define WIFI_SSID       "YOUR_2_4_GHZ_WIFI_NAME"
#define WIFI_PASSWORD   "YOUR_WIFI_PASSWORD"
#define PI_IP_ADDRESS   "THE_PI_IP_FROM_STEP_1"
```

`network_config.h` is ignored by Git, so the password will not be uploaded. The ESP32 and Raspberry Pi must be connected to the same network. The original ESP32 uses 2.4 GHz Wi-Fi.

For the portable Pi-hosted network, use:

```c
#define WIFI_SSID       "PiCar-Controller"
#define WIFI_PASSWORD   "THE_HOTSPOT_PASSWORD"
#define PI_IP_ADDRESS   "192.168.50.1"
```

Stage the NetworkManager hotspot profile on the Pi without activating it:

```bash
cd ~/picar-controller/raspberry_pi
PICAR_HOTSPOT_PASSWORD='THE_HOTSPOT_PASSWORD' ./setup_picar_hotspot.sh
```

Activation disconnects the Pi from the current home Wi-Fi. Connect the laptop to `PiCar-Controller`, then use `ssh pi@192.168.50.1`.

## 3. Copy the receiver from the Mac to the Pi

Run this in a regular Mac terminal, not inside the SSH session:

```bash
scp "/Users/chidumebinkata/Downloads/esp32 picar controller/esp32_picar_controller/raspberry_pi/udp_receiver.py" pi@picarx.local:~/udp_receiver.py
```

## 4. Start the receiver on the Pi in dry-run mode

Run this inside the SSH session:

```bash
python3 ~/udp_receiver.py
```

It should first say that it is waiting for packets on UDP port 3333. Move the joystick and confirm that X, Y, steering, and throttle change without moving the car.

## 5. Build and flash the ESP32

Run this in an ESP-IDF terminal on the Mac:

```bash
cd "/Users/chidumebinkata/Downloads/esp32 picar controller/esp32_picar_controller"
idf.py build
idf.py -p /dev/cu.usbserial-0001 flash monitor
```

After Wi-Fi connects, the ESP32 monitor prints its IP address and the Pi terminal begins showing X, Y, normalized steering and throttle, sequence number, and packet status.

## 6. Armed test with the wheels raised

Stop dry-run mode with Ctrl+C. Raise both rear wheels and run:

```bash
python3 ~/udp_receiver.py --arm --max-power 20
```

Centering the joystick commands zero motor power. The UDP timeout also stops the motors if controller packets disappear. If steering or throttle is reversed, stop with Ctrl+C and change only the corresponding direction setting in `udp_receiver.py`.

Use `Ctrl+C` to stop the Python receiver. Use `Ctrl+]` to leave the ESP-IDF serial monitor.
