"""Per-command success criteria, independent of episode-latched benchmark flags."""
import re

class TaskCheck:
    def __init__(self, instruction, mode, initial_grasp, initial_lift, steps=6):
        if mode == 'auto':
            text = instruction.strip().lower()
            mode = ('pick' if re.match(r'^(pick\b|grasp\b|grab\b|lift\b)', text)
                    else 'release' if re.match(r'^(release\b|drop\b|let go\b)', text)
                    else 'manual')
        if mode not in ('pick','release','manual'): raise ValueError('Modo de sucesso inválido')
        if steps < 1: raise ValueError('confirmation_steps deve ser positivo')
        self.mode=mode; self.steps=steps; self.streak=0
        self.fresh_pick=not(initial_grasp and initial_lift)
        self.seen_grasp=bool(initial_grasp); self.release_streak=0
    def update(self, grasp, lifted):
        if self.mode=='manual': return None
        if self.mode=='pick':
            if not self.fresh_pick:
                self.release_streak=0 if grasp else self.release_streak+1
                if self.release_streak>=2: self.fresh_pick=True
            condition=self.fresh_pick and grasp and lifted
        else:
            self.seen_grasp |= bool(grasp)
            condition=self.seen_grasp and not grasp
        self.streak=self.streak+1 if condition else 0
        return self.streak>=self.steps
