#!/usr/bin/env bash
kpackagetool6 -t Plasma/Applet -i ../de.netzgoblin.steamerizer
systemctl --user restart plasma-plasmashell
