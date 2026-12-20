"""Unsafe backups must fail before Undo exchanges any reports."""
import os
from pathlib import Path
import signal
import tempfile
import unittest

import reader
from retro import keyboard as kb, sim


class BackupLimits(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / 'popup-apply-abcdefgh'
        self.folder.mkdir()
        self.device = sim.SimKeyboard()
        kb.Keyboard(self.device).snapshot().save(self.folder)
        self.device.tx.clear()

    def refused(self):
        for action in (reader.plan_undo, reader.apply_undo):
            args = () if action == reader.plan_undo else (self.folder.name, ['6d:69:68'])
            with self.assertRaises((ValueError, OSError)):
                action(self.device, *args, root=self.root)
            self.assertEqual(self.device.tx, [])

    def test_root_symlink_allowed_but_not_backup_link(self):
        link = self.root / 'root-link'
        link.symlink_to(self.root)
        self.assertEqual(kb.State.load(link / self.folder.name).slots, self.device.slots)
        self.folder.symlink_to(self.folder.rename(self.root / 'other'))
        self.refused()

    def test_file_symlinks(self):
        for name in ('slots.json', 'volume.bin'):
            with self.subTest(name=name):
                path = self.folder / name
                target = path.rename(self.root / name)
                path.symlink_to(target)
                self.refused()
                target.replace(path)

    def test_bad_manifest(self):
        path = self.folder / 'slots.json'
        original = path.read_bytes()
        for data in (original + b' ' * 4096, b'{}', b'[]', b'{"00":1}',
                     original.replace(b'104', b'true'), b'[' * 1024,
                     original.replace(b'104', b'105'), b'{"6c":104,' + original[1:]):
            with self.subTest(size=len(data)):
                path.write_bytes(data)
                self.refused()

    def test_invalid_reports(self):
        path = self.folder / 'volume.bin'
        data = path.read_bytes()
        for bad in (data[:-1], data + b'x', bytes(33)):
            with self.subTest(size=len(bad)):
                path.write_bytes(bad)
                self.refused()

    def test_extra_report(self):
        (self.folder / 'extra.bin').write_bytes(bytes(33))
        self.refused()

    def test_fifo(self):
        path = self.folder / 'slots.json'
        path.rename(self.root / 'original')
        os.mkfifo(path)

        def blocked(*_):
            self.fail('blocked opening FIFO')

        old = signal.signal(signal.SIGALRM, blocked)
        try:
            signal.alarm(2)
            self.refused()
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)

    def test_root_scan_is_bounded_even_for_unrelated_entries(self):
        for i in range(4096):
            (self.root / str(i)).touch()
        with self.assertRaisesRegex(ValueError, 'too many backup entries'):
            reader.plan_undo(self.device, self.root)
        self.assertEqual(self.device.tx, [])

    def test_unrelated_empty_slot_cannot_expand_popup_reads(self):
        kb.Keyboard(self.device).snapshot([0x47]).save(self.folder)
        self.device.tx.clear()
        self.refused()
