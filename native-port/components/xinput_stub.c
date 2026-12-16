/*
 * xinput_stub.c — "Replace XInput" component.
 *
 * Driver.exe imports XINPUT1_3.dll ordinals 2,4,3 (XInputSetState,
 * XInputEnable, XInputGetCapabilities). This native library exports the
 * full XInput 1.3 API and reports "no controller connected" so the game
 * falls back to keyboard/mouse instead of blocking on a pad.
 *
 * Build: gcc -shared -fPIC -O2 -o libXINPUT1_3.so xinput_stub.c
 */
#include <stdint.h>

typedef uint32_t DWORD;
typedef int32_t  BOOL;
typedef uint8_t  BYTE;
typedef int16_t  SHORT;

typedef struct { uint16_t wButtons; BYTE bLeftTrigger, bRightTrigger; SHORT sThumbLX, sThumbLY, sThumbRX, sThumbRY; } XINPUT_GAMEPAD;
typedef struct { DWORD dwPacketNumber; XINPUT_GAMEPAD Gamepad; } XINPUT_STATE;
typedef struct { uint16_t wLeftMotorSpeed, wRightMotorSpeed; } XINPUT_VIBRATION;
typedef struct { BYTE Type, SubType; uint16_t Flags; XINPUT_GAMEPAD Gamepad; XINPUT_VIBRATION Vibration; } XINPUT_CAPABILITIES;

#define ERROR_DEVICE_NOT_CONNECTED 1167
#define ERROR_SUCCESS 0

__attribute__((visibility("default")))
DWORD XInputGetState(DWORD dwUserIndex, XINPUT_STATE *pState) {
    (void)dwUserIndex;
    if (pState) { pState->dwPacketNumber = 0; pState->Gamepad.wButtons = 0;
        pState->Gamepad.bLeftTrigger = pState->Gamepad.bRightTrigger = 0;
        pState->Gamepad.sThumbLX = pState->Gamepad.sThumbLY = 0;
        pState->Gamepad.sThumbRX = pState->Gamepad.sThumbRY = 0; }
    return ERROR_DEVICE_NOT_CONNECTED;
}

__attribute__((visibility("default")))
DWORD XInputSetState(DWORD dwUserIndex, XINPUT_VIBRATION *pVibration) {
    (void)dwUserIndex; (void)pVibration;
    return ERROR_DEVICE_NOT_CONNECTED;
}

__attribute__((visibility("default")))
DWORD XInputGetCapabilities(DWORD dwUserIndex, DWORD dwFlags, XINPUT_CAPABILITIES *pCapabilities) {
    (void)dwUserIndex; (void)dwFlags;
    if (pCapabilities) {
        pCapabilities->Type = 0; pCapabilities->SubType = 0; pCapabilities->Flags = 0;
    }
    return ERROR_DEVICE_NOT_CONNECTED;
}

__attribute__((visibility("default")))
void XInputEnable(BOOL enable) { (void)enable; }

/* XInput 1.3 extras that some titles probe. */
__attribute__((visibility("default")))
DWORD XInputGetBatteryInformation(DWORD dwUserIndex, BYTE devType, void *out) {
    (void)dwUserIndex;(void)devType;(void)out; return ERROR_DEVICE_NOT_CONNECTED;
}
__attribute__((visibility("default")))
DWORD XInputGetKeystroke(DWORD dwUserIndex, DWORD dwReserved, void *out) {
    (void)dwUserIndex;(void)dwReserved;(void)out; return ERROR_DEVICE_NOT_CONNECTED;
}

/* Ordinal-name aliases (ELF cannot encode PE ordinals; exported by name). */
__attribute__((visibility("default")))
DWORD XInputGetStateOrdinal1(DWORD u, XINPUT_STATE *s) { return XInputGetState(u, s); }
