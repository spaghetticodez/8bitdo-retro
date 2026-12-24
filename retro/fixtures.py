"""Replies measured on the maintainer's devices, zero padding stripped.

Keyboard: `kb-backup-cxhahlot`, 2026-12-19, wired 2dc8:5200 (profile Omarchy, B/A/K1/K2 = F13/F14/F17/F18).
Mouse: `wired-inspect-qx_zlhy2`, 2026-12-19, wired R8 N Edition 10.14 (1200 DPI, 1000 Hz, F15/F16).
"""

KEYBOARD = {
    'volume': '548902',
    'flags': '5488',
    'profile': '54800e00004f006d00610072006300680079',
    'remaps': '54816c076d0774077507',
    'macros': '5482',
    'slot-6c': '54836c070068',
    'slot-6d': '54836d070069',
    'slot-74': '54837407006c',
    'slot-75': '54837507006d',
}

MOUSE = {
    'version': '2104041150001003015001000a25022717200e01',
    'edition': '2106251100000001',
    'left': '21062711',
    'lift': '2106261101',
    'speed': '21062411',
    'direction': '21062311',
    'dpi-x': '21062811003f2003b00440066009800c0019',
    'dpi-y': '21062811013f2003b00440066009800c0019',
    'stage': '210612110601b0042003b00440066009800c0019',
    'rate': '21060d1106020000fa00f401e803d007a00f401f',
    'name-1': '21061c11',
    'buttons-1': '21061411090102000102000000000203',
    'buttons-3': '21061411090302000305000000000404',
    'buttons-5': '210614110905020009f3000000000af4',
    'buttons-7': '21061411090702000720000000000821',
}

# Relayed replies through the receiver 2dc8:5206, 2026-12-24 (1600 DPI, wireless rate 500 Hz).
# The rest equalled the cable replies above from the second byte on.
MOUSE_RECEIVER = {
    **{name: '01' + reply[2:] for name, reply in MOUSE.items()},
    'stage': '0106121106024006' + '2003b00440066009800c0019',
    'rate': '01060d1105010000fa00f401e803d007a00f',
    'name-2': '01061c11000020',
}


def receiver_reply(name):
    return bytes.fromhex(MOUSE_RECEIVER[name]).ljust(64, b'\0')


def keyboard_reply(name):
    return bytes.fromhex(KEYBOARD[name]).ljust(33, b'\0')


def mouse_reply(name):
    return bytes.fromhex(MOUSE[name]).ljust(64, b'\0')
