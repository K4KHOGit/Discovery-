// Discovery+ V1 P4 — slimmer case (2026-12-12).
// P4 = P3 with the front shell cut from 21.6 to 18.5 mm tall (whole case 24.0 -> 20.9 mm).
// Rear lid unchanged. Inside depth from the screen-face ledge to the lid is now 17.7 mm.
// Discovery+ V1 P3 — fit fixes after first P2 fitting (2026-12-12).
// P3 changes vs P2:
//   a. Front bezel 5.5 mm on all sides (was ~8-9): window 60.7 x 101 mm. The glass is still
//      held by a 3.25 mm (sides) / 2.25 mm (ends) lip; the screen's own black glass edge
//      now shows inside the printed frame.
//   b. Openings re-placed from fit photos: USB-C y -23.2..1.5, RST/BOOT y 2.7..16 (RST was
//      half covered), 1.2 mm divider between them.
//   c. New BAT plug opening (y -37..-26) so the plug and its wires no longer push the side wall.
//   d. SD opening: x -1.5..20 (extended ~5 mm to the right as seen looking at the top edge,
//      screen side up), 4 mm tall centred on the card (z 6.5-10.5 from the front face).
// Below: original P2 header.
// Discovery+ V1 P2 — cosmetic revision of P1 (2026-12-12).
// Units mm. All P1 fit dimensions are unchanged (glass pocket, window, depth, lid fit,
// SD opening, ring groove, side screw pilots). P2 adds:
//   1. Chamfered vertical corners (3 mm), cavity/lip corners relieved to keep >=1.4 mm wall.
//   2. Debossed "Discovery+" / "V1 P2" logo on the rear (0.4 mm deep), below the ring.
//   3. Two rows of rear vent slots (through) near the bottom of the lid.
//   4. Side I/O split into a dual-USB-C opening and a separate button opening
//      (replaces the single 60 mm slot). The two USB-C ports are only ~12 mm apart,
//      so they share one opening: separate holes would leave <1 mm between them and
//      block the plugs' moulded ends.
// Front view: USB edge on right. Rear view (from +Z): USB edge left, SD edge top.
// Front shell prints face down; rear lid prints exterior down.
part="front"; // front, rear, gauge
W=71.7; H=112; front_h=18.5; D=front_h+2.4; // P4: was D=24
wall=1.9; face=0.8; rear=2.4;
glass_w=67.2; glass_h=105.5;
bezel=5.5; window_w=W-2*bezel; window_h=H-2*bezel; window_x=0; window_y=0;
ring_od=56.4; ring_id=45.6; ring_depth=0.6;
corner_c=3;          // outer corner chamfer leg
edge_r=0.6;          // softening on chamfer edges
// Corner limits (|x|+|y| <= k): glass/PCB corner sits at 33.6+52.75 = 86.35
k_cavity=86.8;       // ~0.3 mm clear of glass/PCB corners
k_lip=86.45;         // lid lip, 0.35 mm inside k_cavity
// Side I/O (rear-view y, PCB assumed centred; USB-C centres from caliper photos)
usb_y_min=-23.2; usb_y_max=1.5; usb_z_min=3.2; usb_z_max=12.5;   // USB-C at y~-15.9 and ~-4.0
btn_y_min=2.7;  btn_y_max=16.0; btn_z_min=3.2; btn_z_max=12.5;   // RST ~+4.3, BOOT ~+11.3 (from fit photos)
bat_y_min=-37.0; bat_y_max=-26.0; bat_z_min=3.2; bat_z_max=12.5;  // BAT plug ~-31.4 (from fit photos)
sd_x_min=-1.5; sd_x_max=20.0; sd_z=8.5; sd_h=4.0;                 // SD: card seen at z~8-9.5, socket runs past old right edge
// Logo and vents (rear lid, rear view)
logo1="Discovery+"; logo1_size=5.6; logo1_y=-35.6;
logo2="V1 P4";      logo2_size=3.4; logo2_y=-41.4;
logo_font="DejaVu Sans:style=Bold Oblique"; logo_depth=0.4;
vent_len=7; vent_w=1.8; vent_rows=[-45.6,-49.4]; vent_cols=[-9,0,9];
$fn=96;

module chamf2d(w,h,k){ intersection(){ square([w,h],center=true); rotate(45) square((2*k)/sqrt(2),center=true); } }
module outer2d(){ offset(r=edge_r) offset(delta=-edge_r) chamf2d(W,H,W/2+H/2-corner_c); }
module shell(z){ linear_extrude(height=z) outer2d(); }
module cavity(z){ linear_extrude(height=z) chamf2d(W-2*wall,H-2*wall,k_cavity); }
module pocket(z){ linear_extrude(height=z) offset(r=0.7) offset(delta=-0.7) square([W-2*wall,106.2],center=true); }
module window(z){ linear_extrude(height=z) offset(r=0.6) offset(delta=-0.6) square([window_w,window_h],center=true); }
// rounded slot through the -X side wall, spanning y and z ranges
module side_slot(y0,y1,z0,z1){ r=min(2,(z1-z0)/2-0.01);
  translate([-W/2-1,0,0]) rotate([90,0,90]) linear_extrude(height=wall+2)
    translate([(y0+y1)/2,(z0+z1)/2]) offset(r=r) square([y1-y0-2*r,z1-z0-2*r],center=true); }

module front(){ difference(){ shell(D-rear);
  translate([0,0,face]) pocket(3.0);
  translate([0,0,3.8]) cavity(D);
  translate([window_x,window_y,-0.1]) window(face+0.2);
  side_slot(usb_y_min,usb_y_max,usb_z_min,usb_z_max);
  side_slot(btn_y_min,btn_y_max,btn_z_min,btn_z_max);
  side_slot(bat_y_min,bat_y_max,bat_z_min,bat_z_max);
  // SD access (P3): wide, short slot with rounded ends
  translate([0,H/2+1,0]) rotate([90,0,0]) linear_extrude(height=wall+2)
    translate([(sd_x_min+sd_x_max)/2,sd_z]) offset(r=sd_h/2-0.01) square([sd_x_max-sd_x_min-sd_h,0.02],center=true);
  // side pilot holes for optional lid screws, unchanged from P1
  for(s=[-1,1], y=[-40,40]) translate([s*(W/2),y,D-rear-1.5]) rotate([0,90,0]) cylinder(h=wall*2+2,d=2.2,center=true);
}}

module rear_lid(){ // model coords: lip z 0-3.1, plate z 3-5.4, exterior face at z=5.4
 difference(){ union(){ translate([0,0,3]) shell(rear);
   linear_extrude(height=3.1) difference(){ chamf2d(W-2*wall-0.5,H-2*wall-0.5,k_lip);
     offset(delta=-1.6) chamf2d(W-2*wall-0.5,H-2*wall-0.5,k_lip); } }
  // ring groove
  translate([0,0,3+rear-ring_depth]) difference(){ cylinder(d=ring_od,h=ring_depth+0.1); translate([0,0,-0.1]) cylinder(d=ring_id,h=ring_depth+0.3); }
  // pilot holes into lip
  for(s=[-1,1],y=[-40,40]) translate([s*(W/2-wall-0.25-0.8),y,1.5]) rotate([0,90,0]) cylinder(h=3.2,d=1.5,center=true);
  // debossed logo (reads correctly from the rear)
  translate([0,0,3+rear-logo_depth]) linear_extrude(height=logo_depth+0.1){
    translate([0,logo1_y]) text(logo1,size=logo1_size,font=logo_font,halign="center");
    translate([0,logo2_y]) text(logo2,size=logo2_size,font=logo_font,halign="center"); }
  // vent slots, through the plate
  for(y=vent_rows,x=vent_cols) translate([x,y,2]) linear_extrude(height=rear+2)
    offset(r=vent_w/2-0.01) square([vent_len-vent_w,0.02],center=true);
 }}

module gauge(){ difference(){ shell(2); translate([0,0,face]) pocket(3); translate([window_x,window_y,-0.1]) window(3); }}

if(part=="front") front();
else if(part=="rear") translate([0,0,5.4]) rotate([180,0,0]) rear_lid();
else if(part=="assembly"){ color("dimgray") front(); color("gray") translate([0,0,18.6]) rear_lid(); }
else gauge();
