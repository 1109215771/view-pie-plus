bl_info = {"name":"View Pie Plus","author":"Liya / Codex","version":(2,5,6),
           "blender":(5,3,0),"location":"3D View > ~ / Z","category":"3D View",
           "description":"视图与着色饼菜单扩展，按住移动，松开执行"}

import bpy, gpu, blf
from time import perf_counter
from gpu_extras.batch import batch_for_shader

live = None
keys = []
labels = ("查看全部", "锁定视图到摄像机", "局部视图", "摄像机边界框", "切换摄像机", "正交", "实体线框", "独显", "选择到摄像机")
axes = [(e.identifier,e.name,e.description,e.icon,i) for i,e in
        enumerate(bpy.ops.view3d.view_axis.get_rna_type().properties["type"].enum_items)]

from math import sin,cos,pi,sqrt

def groups(x,y,s,radius,shade=False):
    # Anchor each outer column to the corresponding native pie edge.
    d=radius*s/sqrt(2)
    result=[]
    blf.size(0,round(12*s))
    bh=round(30*s)
    gap=max(1,round(4*s))
    step=bh+gap
    if shade:
        return result
    for side,key,order in ((1,"View Selected",(0,2,7)),(-1,"View Camera",(4,8,1,3))):
        name=bpy.app.translations.pgettext_iface(key,"Operator")
        if name=="查看所选": bw=round(109*s)
        elif name=="摄像机视图": bw=round(120*s)
        else: bw=round(blf.dimensions(0,name)[0]+63*s)
        native=x+round(d) if side>0 else x-int(d)-bw
        # No edge folding or clamping. The first row aligns with the parent.
        px=native+bw/2
        py=y-int(d)
        dx=side*(bw+gap)-bw/2
        children=tuple((idx,dx,-(bh//2)-row*step) for row,idx in enumerate(order))
        result.append((px,py,bw,bh,children))
    bottom=bpy.app.translations.pgettext_iface("Bottom","Operator")
    width=round(77*s) if bottom=="底" else round(blf.dimensions(0,bottom)[0]+63*s)
    result.append((x,y-round(radius*s)-bh/2,width,bh,((5,-width/2,-bh//2-step),)))
    return result

def hit(rects,x,y):
    return next((i for i,(l,b,w,h) in rects.items()
                 if l<=x<l+w and b<=y<b+h),-1)

def paint(shader,points,color,mode="TRI_FAN"):
    shader.bind()
    shader.uniform_float("color",color)
    batch_for_shader(shader,mode,{"pos":points}).draw(shader)

def rounded(shader,x,y,w,h,r,color):
    pts=[]
    for k,(cx,cy) in enumerate(((x+w-r,y+h-r),(x+r,y+h-r),(x+r,y+r),(x+w-r,y+r))):
        for n in range(7):
            t=(k+n/6)*pi/2
            pts.append((cx+r*cos(t),cy+r*sin(t)))
    paint(shader,pts,color)

def icon(shader,i,x,y,s,col,view):
    def line(*pts):
        paint(shader,[(x+a*s,y+b*s) for a,b in pts],col,"LINE_STRIP")
    if i==0:
        for a in (-1,1):
            for b in (-1,1): line((2*a,6*b),(6*a,6*b),(6*a,2*b))
    elif i==1:
        line((-5,-6),(5,-6),(5,1),(-5,1),(-5,-6))
        line((0,-2),(0,-4))
        if view.lock_camera:
            line((-3,1),(-3,5),(-2,6),(2,6),(3,5),(3,1))
        else:
            line((-3,1),(-3,5),(-2,6),(2,6),(3,5),(3,4))
    elif i==5:
        line((-6,-6),(3,-6),(3,3),(-6,3),(-6,-6))
        line((-6,3),(-3,6),(6,6),(6,-3),(3,-6))
        line((3,3),(6,6))
    elif i in (4,8):
        line((-6,-4),(2,-4),(2,4),(-6,4),(-6,-4))
        line((2,1),(6,4),(6,-4),(2,-1))
        if i==8:
            line((-5,0),(-1,0))
            line((-3,-2),(-3,2))
    elif i in (2,7):
        line((0,6),(-6,3),(-6,-3),(0,-6),(6,-3),(6,3),(0,6))
        line((-6,3),(0,0),(6,3))
        line((0,0),(0,-6))
    else:
        line((-6,-4),(6,-4),(6,4),(-6,4),(-6,-4))
        line((-2,0),(2,0))
        line((0,-2),(0,2))

def anchored_rects(q,progress):
    result={}
    ox,oy=q.origin
    for px,py,w,h,children in q.groups:
        # One shared translation for each parent. No child easing or scaling.
        ax=ox+(px-ox)*progress
        ay=oy+(py-oy)*progress
        for index,dx,dy in children:
            result[index]=(round(ax+dx),round(ay+dy),w,h)
    return result

def faded(color,alpha):
    return (*color[:3],color[3]*alpha)

def overlapping_panels(q,screen):
    # Only watch panels crossed by the pie, including in adjacent 3D views.
    rects=(*q.rects.values(),*anchored_rects(q,1.).values())
    left=q.ox+min(x for x,y,w,h in rects)
    right=q.ox+max(x+w for x,y,w,h in rects)
    bottom=q.oy+min(y for x,y,w,h in rects)
    top=q.oy+max(y+h for x,y,w,h in rects)
    return [r for a in screen.areas if a.type=='VIEW_3D' for r in a.regions
            if r.type!='WINDOW' and r.width>1 and r.height>1
            and r.x<right and r.x+r.width>left and r.y<top and r.y+r.height>bottom]

def draw(q,*args):
    if live is not q: return
    region=bpy.context.region
    if region==q.region:
        ox,oy=q.ox,q.oy
    elif region in q.panels:
        # Blender composites panels after the cursor layer. Use panel-local
        # pixels for the overlap, keeping hit tests in the original viewport.
        ox,oy=q.ox-region.x,q.oy-region.y
    else: return

    rects=q.rects
    t=max(0.,min(1.,(q.elapsed-q.delay)/q.fade))
    alpha=t*t*(3-2*t)
    q.visible=rects if alpha>=0.32 else {}
    if alpha<=0.001: return
    hot_index=hit(q.visible,*q.pointer)
    view=q.area.spaces.active
    theme=bpy.context.preferences.themes[0].user_interface.wcol_pie_menu
    shader=gpu.shader.from_builtin("UNIFORM_COLOR")
    blf.size(0,round(12*q.scale))
    clip=gpu.state.scissor_get()
    gpu.state.scissor_set(*gpu.state.viewport_get())
    old=gpu.state.blend_get()
    gpu.state.blend_set('ALPHA')
    try:
        for i,(x,y,w,h) in rects.items():
            x+=ox
            y+=oy
            if region.type!='WINDOW' and (x+w<=0 or y+h<=0 or x>=region.width or y>=region.height):
                continue
            gpu.state.blend_set("ALPHA")
            disabled=i==3 and not q.in_camera
            # Local View belongs to this SpaceView3D, including changes via /.
            active=((i in (2,7) and view.local_view is not None) or
                    (i==1 and view.lock_camera) or
                    (i==5 and q.region.data.view_perspective=='ORTHO'))
            highlighted=(i==hot_index or active) and not disabled
            col=(*(theme.text_sel if highlighted else theme.text),alpha*(0.42 if disabled else 1))
            r=round(theme.roundness*h*.35)
            rounded(shader,x,y,w,h,r,faded(theme.outline,alpha**4))
            rounded(shader,x+1,y+1,w-2,h-2,max(0,r-1),faded(theme.inner_sel if highlighted else theme.inner,alpha))
            mid=y+h/2
            icon(shader,i,x+16*q.scale,mid,q.scale,col,view)
            size=round(12*q.scale)
            inset=round((26 if i==1 else 31)*q.scale)
            blf.size(0,size)
            while size>8 and blf.dimensions(0,labels[i])[0]>w-inset-5*q.scale:
                size-=1
                blf.size(0,size)
            blf.position(0,x+inset,round(mid-size*.4),0)
            blf.color(0,*col)
            blf.draw(0,labels[i])
    finally:
        gpu.state.scissor_set(*clip)
        gpu.state.blend_set(old)

# Keep enum strings alive while Blender owns the native search popup.
_camera_items=[]

def camera_items(self,context):
    return _camera_items

class VIEW3D_OT_plus_camera_search(bpy.types.Operator):
    bl_idname="view3d.plus_camera_search"
    bl_label="切换摄像机"
    bl_description="仅切换当前视口的摄像机，保持场景渲染相机不变"
    bl_property="camera_id"
    bl_options={'INTERNAL'}
    camera_id: bpy.props.EnumProperty(name="摄像机",items=camera_items,options={'SKIP_SAVE'})

    def invoke(self,c,e):
        global _camera_items
        cams=sorted((o for o in c.scene.objects if o.type=='CAMERA'),
                    key=lambda o:o.name.casefold())
        if not cams:
            self.report({'INFO'},"当前场景没有摄像机")
            return {'CANCELLED'}
        _camera_items=[(str(o.session_uid),o.name_full,"切换当前视口至 "+o.name_full,
                        'CAMERA_DATA',n) for n,o in enumerate(cams)]
        c.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self,c):
        try:
            cam=next((o for o in c.scene.objects if o.type=='CAMERA'
                      and str(o.session_uid)==self.camera_id),None)
            if not cam or c.area.type!='VIEW_3D' or not c.region_data:
                self.report({'WARNING'},"摄像机或原视口已失效")
                return {'CANCELLED'}
            c.space_data.use_local_camera=True
            c.space_data.camera=cam
            c.region_data.view_perspective='CAMERA'
            c.area.tag_redraw()
        except ReferenceError:
            return {'CANCELLED'}
        return {'FINISHED'}

def select_view_camera(c,report):
    if c.mode!='OBJECT':
        report({'INFO'},"请在物体模式下选择摄像机")
        return
    view=c.space_data
    camera=view.camera if view.use_local_camera else c.scene.camera
    if not camera or camera.type!='CAMERA' or camera not in c.selectable_objects:
        report({'INFO'},"当前视口没有可选的摄像机")
        return
    camera.select_set(True,view_layer=c.view_layer)
    for obj in c.selected_objects:
        if obj!=camera:
            obj.select_set(False,view_layer=c.view_layer)
    c.view_layer.objects.active=camera

def extra(c,i):
    if i==5:
        bpy.ops.view3d.view_persportho("INVOKE_REGION_WIN")
        return
    if i==6:
        overlay=c.space_data.overlay
        overlay.show_wireframes=not overlay.show_wireframes
        return
    if i==4:
        bpy.ops.view3d.plus_camera_search('INVOKE_REGION_WIN')
        return
    if i==0: bpy.ops.view3d.view_all("INVOKE_REGION_WIN",center=False)
    elif i==1: c.space_data.lock_camera=not c.space_data.lock_camera
    elif i in (2,7): bpy.ops.view3d.localview("INVOKE_REGION_WIN",frame_selected=i==2)
    elif i==3:
        if bpy.ops.view3d.view_center_camera.poll():
            bpy.ops.view3d.view_center_camera("INVOKE_REGION_WIN")

class VIEW3D_OT_plus_dispatch(bpy.types.Operator):
    bl_idname="view3d.plus_dispatch"
    bl_label="View"
    bl_options={'INTERNAL'}
    type: bpy.props.EnumProperty(items=axes,options={"SKIP_SAVE"})
    action: bpy.props.StringProperty(default="axis",options={"SKIP_SAVE"})
    def invoke(self,c,e):

        idx=-1
        if live:
            if e.type=='LEFTMOUSE' or (e.type==live.trigger and e.value=='RELEASE'):
                idx=hit(live.visible,e.mouse_x-live.ox,e.mouse_y-live.oy)
            live.close()
        if idx>=0:
            try:
                if idx==8: select_view_camera(c,self.report)
                else: extra(c,idx)
            except RuntimeError as err: self.report({'WARNING'},str(err))
            return {'FINISHED'}
        if self.action in {'WIREFRAME','SOLID','MATERIAL','RENDERED'}:
            c.space_data.shading.type=self.action
        elif self.action=="wire_overlay": extra(c,6)
        elif self.action=="axis": bpy.ops.view3d.view_axis("INVOKE_REGION_WIN",type=self.type)
        elif self.action=="camera": bpy.ops.view3d.view_camera("INVOKE_REGION_WIN")
        else: bpy.ops.view3d.view_selected("INVOKE_REGION_WIN")
        return {'FINISHED'}

class VIEW3D_MT_plus(bpy.types.Menu):
    bl_label="View"
    def draw(self,c):
        # Reuse the stock menu definition and Blender's pie geometry.
        # Only substitute operator targets to arbitrate the release event.
        native=self.layout.menu_pie()
        class Adapter:
            def menu_pie(self): return self
            def operator_enum(self,op,prop):
                native.operator_enum("view3d.plus_dispatch" if op=="view3d.view_axis" else op,prop)
            def operator(self,op,**kw):
                action={"view3d.view_camera":"camera","view3d.view_selected":"selected"}.get(op)
                if not action: return native.operator(op,**kw)
                button=native.operator("view3d.plus_dispatch",**kw)
                button.action=action
                return button
        from types import SimpleNamespace
        bpy.types.VIEW3D_MT_view_pie.draw(SimpleNamespace(layout=Adapter()),c)

class VIEW3D_MT_plus_shading(bpy.types.Menu):
    bl_label="Shading"
    def draw(self,c):
        pie=self.layout.menu_pie()
        v=c.space_data
        prefs=c.window_manager.keyconfigs.active.preferences
        extended=getattr(prefs,'use_v3d_shade_ex_pie',False)
        for item in v.shading.bl_rna.properties["type"].enum_items:
            if extended and item.identifier=='MATERIAL':
                from bl_ui.space_view3d import _toggle_xray_operator
                _toggle_xray_operator(pie,c)
                pie.prop(v.overlay,"show_overlays",text="Toggle Overlays",icon='OVERLAY')
            op=pie.operator("view3d.plus_dispatch",text=bpy.app.translations.pgettext_iface(item.name),translate=False,icon=item.icon,
                            depress=v.shading.type==item.identifier)
            op.action=item.identifier
        # Pie slots follow W, E, S, N, NW, NE, SW, SE.
        # Keep all existing directions, including the optional extended pie.
        if not extended:
            pie.separator()
            pie.separator()
        op=pie.operator("view3d.plus_dispatch",text="实体线框",translate=False,
                        icon='SHADING_WIRE',depress=v.overlay.show_wireframes)
        op.action="wire_overlay"

class VIEW3D_OT_plus_watch(bpy.types.Operator):
    """Installed below the popup. The pie consumes motion until it closes."""
    bl_idname="view3d.plus_watch"
    bl_label="View Pie Lifetime"
    bl_options={'INTERNAL'}
    def invoke(self,c,e):
        self.owner=live
        # Nested INVOKE_DEFAULT operators receive the window event state
        # that Blender uses for the popup, not the queued shortcut position.
        self.owner.place(c,e.mouse_x,e.mouse_y)
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def modal(self,c,e):
        if live is not self.owner:
            return {'FINISHED','PASS_THROUGH'}
        if e.type=='MOUSEMOVE':
            live.close()
            return {'FINISHED','PASS_THROUGH'}
        return {'PASS_THROUGH'}

class VIEW3D_OT_plus_hold(bpy.types.Operator):
    bl_idname="view3d.plus_hold"
    bl_label="View Pie Plus"
    bl_options={'INTERNAL','MODAL_PRIORITY'}
    def redraw(self):
        self.area.tag_redraw()
        for region in self.panels:
            region.tag_redraw()

    def close(self):
        global live
        if live is not self: return
        live=None
        self.visible=self.rects={}
        self.groups=()
        self.origin=self.pointer=None
        if self.handler is not None:
            bpy.types.WindowManager.draw_cursor_remove(self.handler)
            self.handler=None
        for kind,handle in self.panel_handlers.items():
            bpy.types.SpaceView3D.draw_handler_remove(handle,kind)
        self.panel_handlers.clear()
        self.redraw()
        self.panels.clear()

    def place(self,c,wx,wy):
        self.origin=(wx-self.ox,wy-self.oy)
        radius=c.preferences.view.pie_menu_radius
        layout=groups(*self.origin,self.scale,radius,self.trigger=="Z")
        # Translate with Blender's window-level pie bounds, never with editor edges.
        margin=round(11*self.scale)
        if self.trigger=="Z":
            # The native Z pie manages its own placement and boundary handling.
            left=right=0
        else:
            left=margin+int(radius*self.scale/sqrt(2))+layout[1][2]
            right=margin+round(radius*self.scale/sqrt(2))+layout[0][2]
        height=round((radius+41)*self.scale)
        if self.trigger!="Z":
            _,py,_,_,children=layout[1]
            bottom=max(height,self.origin[1]-py-min(dy for _,_,dy in children)+margin)
            self.origin=(max(left,min(c.window.width-right,wx))-self.ox,
                         max(bottom,min(c.window.height-height,wy))-self.oy)
        self.groups=groups(*self.origin,self.scale,radius,self.trigger=="Z")
        self.in_camera=c.region_data.view_perspective=="CAMERA"
        self.elapsed=0.0
        self.rects=anchored_rects(self,0.0)
        self.visible={}
        self.pointer=(wx-self.ox,wy-self.oy)

    def invoke(self,c,e):
        global live
        # Only the popup observer or a confirmed selection ends this session.
        if live is not None: return {'CANCELLED'}
        self.handler=None
        self.panel_handlers={}
        self.panels=[]
        self.trigger=e.type
        self.released=False
        self.area=c.area
        self.region=c.region
        self.ox,self.oy=c.region.x,c.region.y
        self.scale=c.preferences.system.ui_scale
        self.duration=c.preferences.view.pie_animation_timeout/100.0
        self.delay=.012
        self.fade=max(.196,self.duration)
        live=self
        try:
            bpy.ops.view3d.plus_watch('INVOKE_DEFAULT')
            result=bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT',name='VIEW3D_MT_plus_shading' if self.trigger=='Z' else 'VIEW3D_MT_plus' )
            if 'CANCELLED' in result:
                self.close()
                return {'CANCELLED'}
            self.started=perf_counter()
            if self.trigger!='Z':
                self.handler=bpy.types.WindowManager.draw_cursor_add(draw,(self,),'VIEW_3D','WINDOW')
                if c.preferences.system.use_region_overlap:
                    self.panels=overlapping_panels(self,c.screen)
                for kind in {r.type for r in self.panels}:
                    self.panel_handlers[kind]=bpy.types.SpaceView3D.draw_handler_add(
                        draw,(self,),kind,'POST_PIXEL')
            c.window_manager.modal_handler_add(self)
            self.redraw()
        except Exception:
            self.close()
            raise
        return {'RUNNING_MODAL'}
    def modal(self,c,e):
        if live is not self: return {'FINISHED','PASS_THROUGH'}
        if e.type==self.trigger:
            # Let Blender handle the opening key-up once. A popup that is
            # still active owns the shortcut until Blender dismisses it.
            if self.released or e.value in {'PRESS','DOUBLE_CLICK'}:
                return {'RUNNING_MODAL'}
            if e.value=='RELEASE':
                self.released=True
        if self.released and e.type=='LEFTMOUSE' and e.value=='PRESS':
            x=e.mouse_x-self.ox-self.origin[0]
            y=e.mouse_y-self.oy-self.origin[1]
            if x*x+y*y < (c.preferences.view.pie_menu_threshold*self.scale)**2:
                self.close()
                return {'CANCELLED','PASS_THROUGH'}
        if e.type=='MOUSEMOVE':
            self.pointer=(e.mouse_x-self.ox,e.mouse_y-self.oy)
            self.redraw()
        # The native popup supplies TIMER events throughout its lifetime.
        # Mouse motion and viewport redraws never advance the animation.
        if e.type=='TIMER' and self.elapsed<max(self.duration,self.delay+self.fade):
            self.elapsed=perf_counter()-self.started
            phase=min(1.,self.elapsed/self.duration) if self.duration else 1.
            self.rects=anchored_rects(self,phase)
            self.redraw()
        if e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
            self.close()
            return {'CANCELLED','PASS_THROUGH'}
        return {'PASS_THROUGH'}
    def cancel(self,c): self.close()

classes=(VIEW3D_OT_plus_camera_search,VIEW3D_OT_plus_watch,VIEW3D_OT_plus_dispatch,VIEW3D_MT_plus,VIEW3D_MT_plus_shading,VIEW3D_OT_plus_hold)
def register():
    for cls in classes: bpy.utils.register_class(cls)
    kc=bpy.context.window_manager.keyconfigs.addon
    if kc:
        km=kc.keymaps.new(name='3D View',space_type='VIEW_3D')
        keys.append((km,km.keymap_items.new('view3d.plus_hold','ACCENT_GRAVE','PRESS',head=True)))
        keys.append((km,km.keymap_items.new('view3d.plus_hold','Z','PRESS',head=True)))
def unregister():
    if live: live.close()
    for km,k in keys: km.keymap_items.remove(k)
    keys.clear()
    for cls in reversed(classes): bpy.utils.unregister_class(cls)




