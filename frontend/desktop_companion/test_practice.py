import unittest
from keyboard_test import KeyboardTest
from eye_control import BlinkSelect


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.pad = KeyboardTest(1280,720)

    def choose(self, letter, duration=.7, interrupted=False):
        pad = self.pad
        x,y = pad.center(pad.keys.index(letter))
        pad.track(0,x,y)
        pad.track(.3,x,y)
        blink = BlinkSelect()
        for i in range(20):
            blink.feed(i*.04,False,True)
        pad.close()
        for i in range(round(duration/.04)):
            blink.feed(.8+i*.04,True,False)
        if interrupted:
            pad.interrupt()
        pad.release(blink.feed(.8+duration,False,True))

    def test_exercises(self):
        for task in range(3):
            self.pad.task=task
            self.pad.reset()
            for c in self.pad.target:
                self.choose("Space" if c==" " else c)
            self.assertTrue(self.pad.done)
            self.assertEqual(self.pad.correct,len(self.pad.target))

    def test_rejections(self):
        self.choose('H',.12)
        self.choose('H',2)
        self.choose('H',interrupted=True)
        self.assertEqual(self.pad.text,'')

    def test_delete(self):
        self.choose('A')
        self.choose('Delete')
        self.choose('H')
        self.assertEqual((self.pad.text,self.pad.correct,self.pad.attempts,self.pad.deletes),('H',1,2,1))

    def test_unstable(self):
        self.pad.track(0,*self.pad.center(7))
        self.pad.track(.1,*self.pad.center(8))
        self.pad.close()
        self.pad.release(True)
        self.assertEqual(self.pad.text,'')
