# View Pie Plus

A Blender 5.3 add-on extending the native 3D View navigation and shading pies (`~` and `Z`) while preserving default directional gestures.

## Features

- Frame all and toggle Local View, with active-state feedback.
- Align camera to view, frame camera bounds, lock the view to the camera, switch cameras, and select the camera used by the current viewport.
- Additional navigation buttons follow the native pie and appear with a brief fade.
- A solid wireframe overlay toggle in the shading pie, with directional flick activation.

## Install

Download `ViewPiePlus_2_5_6.zip` from the release page. In Blender Preferences > Add-ons, choose Install from Disk, select the archive, and enable View Pie Plus.

## Version 2.5.6

- The camera-view lock button shows the actual viewport lock state: highlighted when locked, gray when unlocked.
- Renamed the camera chooser to Switch Camera and added Select Current Camera below it. Selection uses the active viewport's scene or local camera without changing the view.
- Retains the previous navigation and shading pie behavior. Targeted Blender version: 5.3.
