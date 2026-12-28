import QtQuick
import QtQuick.Controls

Item {
    id: surface
    objectName: "hudSurface"
    // Keep the controls and content at the committed scale during a drag.
    // The window has enough area for either size; the target outline previews
    // the new dimensions without shifting the slider under the pointer.
    property bool scalePreviewing: scaleCtl.pressed && !hud.locked
    property real previewPercent: scalePreviewing ? scaleCtl.value : hud.scalePercent
    property real previewWidth: Math.round(root.width * previewPercent / 100)
    property real previewHeight: Math.round(root.height * previewPercent / 100)
    width: Math.max(Math.round(root.width * hud.scalePercent / 100), previewWidth)
    height: Math.max(Math.round(root.height * hud.scalePercent / 100), previewHeight)
    Item {
    id: root
    objectName: "hudDesign"
    width: 426
    scale: hud.scalePercent / 100
    transformOrigin: Item.TopLeft
    height: body.implicitHeight + 6
    property var d: hud.data
    property color cyan: "#19d8ff"
    property color yellow: "#ffe24d"
    property color whiteInk: "#f5fbff"
    property color off: "#c6d3df"
    property color unknown: "#8b9eaf"
    property var tl: root.d.timeline || ({})
    property int selected: -1
    property int previousId: -1
    onTlChanged: {
        let next=tl.id === undefined ? -1 : tl.id
        if(next!==previousId) {selected=-1;previousId=next}
    }
    Connections { target: hud; function onLockedChanged() { root.selected=-1 } }
    function num(v, digits) {return typeof v==="number" && isFinite(v) ? v.toFixed(digits) : "—"}
    function sec(ms) {return root.num(ms/1000,2)+"s"}
    function roleName(slot) {
        if (!slot || slot.role_source==="conflict") return "未知"
        return slot.display_name || slot.role || "未知"
    }
    component Txt: Text {
        color: root.whiteInk
        font.family: "Microsoft YaHei UI"
        font.pixelSize: 14
        font.bold: true
        verticalAlignment: Text.AlignVCenter
    }
    component NumberText: Txt {
        font.family: "Arial"
        font.italic: true
        font.weight: Font.Black
        style:Text.Raised
        styleColor:"#052349"
    }
    component SkillIcon: Item {
        id: iconItem
        property string assetName
        property color ink: root.off
        Image { id: img; anchors.fill: parent; source: {let state=root.d; return hud.icon(iconItem.assetName,String(iconItem.ink))} fillMode: Image.PreserveAspectFit; smooth:true }
        Txt { anchors.centerIn:parent; visible:img.status!==Image.Ready;text:"—";color:root.unknown }
    }
    Rectangle { visible:!surface.scalePreviewing; anchors.fill:frame; anchors.margins:-3; radius:17; border.width:1; border.color:"#14c4f5"; color:"transparent" }
    Rectangle { visible:!surface.scalePreviewing; anchors.fill:frame; anchors.margins:-1; radius:15; border.width:1; border.color:"#063b6a"; color:"transparent" }
    Canvas { anchors.fill:parent;visible:!surface.scalePreviewing
        onWidthChanged:requestPaint();onHeightChanged:requestPaint()
        onPaint:{let c=getContext("2d");c.reset();let a=height*.15,b=height*.87;
            c.fillStyle="#0966a0";c.beginPath();c.moveTo(0,a+6);c.lineTo(5,a);c.lineTo(5,b);c.lineTo(0,b-6);c.closePath();c.fill();
            c.beginPath();c.moveTo(width,a+6);c.lineTo(width-5,a);c.lineTo(width-5,b);c.lineTo(width,b-6);c.closePath();c.fill();
        }
    }
    Rectangle {
        id: frame
        x:3;y:3;width:420;height:body.implicitHeight;radius:14
        border.width:surface.scalePreviewing?0:2;border.color:"#c8f3ff"
        gradient: Gradient { GradientStop{position:0;color:"#f5112e50"} GradientStop{position:0.56;color:"#ee0f4168"} GradientStop{position:1;color:"#e80c537d"} }
        Canvas {
            anchors.fill:parent; anchors.margins:2; opacity:.16
            onWidthChanged:requestPaint(); onHeightChanged:requestPaint()
            onPaint:{
                let c=getContext("2d");c.reset();c.strokeStyle="#63c5e5";c.lineWidth=.6
                for(let y=0;y<height;y+=29) for(let x=0;x<width;x+=34){
                    c.beginPath();c.moveTo(x,y);c.lineTo(x+17,y+29);c.lineTo(x+34,y);c.closePath();c.stroke();c.beginPath();c.moveTo(x,y+29);c.lineTo(x+17,y);c.lineTo(x+34,y+29);c.stroke()
                    c.fillStyle="#8ad6fb";c.beginPath();c.arc(x+17,y+7,1,0,2*Math.PI);c.fill()
                }
            }
        }
        Column {
            id:body;width:parent.width
            Rectangle {
                width:parent.width;height:77;radius:13
                gradient:Gradient {GradientStop{position:0;color:"#bf0c2446"}GradientStop{position:1;color:"#a60c3254"}}
                SkillIcon {x:12;y:9;width:60;height:60;assetName:"ring";ink:root.cyan}
                Txt {x:77;y:11;text:root.d.main_label||"战斗状态面板";color:root.cyan;font.pixelSize:23;font.weight:Font.Black;font.italic:true}
                Txt {x:77;y:46;width:145;elide:Text.ElideRight;text:"形态  "+(root.d.form||"未知")+"  /  模式  "+(root.d.mode||"未知");color:"#c8deee";font.pixelSize:13}
                Rectangle {x:parent.width-194;y:43;width:90;height:24;radius:4;color:hud.paused?"#325c5123":"#321472a1";border.color:hud.paused?"#a4ffe24d":"#5258d8ff"
                    Canvas{x:7;y:5;width:15;height:14;property bool paused:hud.paused;onPausedChanged:requestPaint()
                      onPaint:{let c=getContext("2d");c.reset();c.fillStyle=paused?"#ffe24d":"#19d8ff";
                          if(paused){c.fillRect(3,2,3,10);c.fillRect(9,2,3,10)}
                          else for(let i=0;i<4;i++)c.fillRect(i*4,4-i%2*3,2,7+i%2*5)}}
                    Txt {x:25;height:parent.height;color:hud.paused?root.yellow:"#93e8ff";text:hud.paused?"已暂停":root.d.source==="example"?"示例数据":root.d.source==="live"?"实时数据":"等待数据";font.pixelSize:12}
                }
                Rectangle {
                    id: pauseButton;objectName:"pauseHudButton";visible:!hud.locked
                    x:parent.width-88;y:17;width:22;height:24;radius:3;border.color:hud.paused?"#ffe24d":"#58d8ff";border.width:1
                    gradient:Gradient{GradientStop{position:0;color:pauseMouse.containsMouse?"#37bdeb":"#177da8"}GradientStop{position:1;color:"#0a4163"}}
                    Canvas{anchors.centerIn:parent;width:13;height:13;property bool paused:hud.paused;onPausedChanged:requestPaint()
                        onPaint:{let c=getContext("2d");c.reset();c.fillStyle=paused?"#ffe24d":"#e4f6ff";
                            if(paused){c.beginPath();c.moveTo(3,1);c.lineTo(12,6.5);c.lineTo(3,12);c.closePath();c.fill()}
                            else{c.fillRect(3,1,3,11);c.fillRect(8,1,3,11)}}}
                    MouseArea{id:pauseMouse;anchors.fill:parent;enabled:!hud.locked;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:hud.togglePause()}
                    ToolTip.visible:pauseMouse.containsMouse && !hud.locked;ToolTip.delay:500;ToolTip.text:"暂停/恢复显示（战斗继续）"
                }
                Rectangle {
                    id: minimizeButton;objectName:"minimizeHudButton";visible:!hud.locked
                    x:parent.width-62;y:17;width:22;height:24;radius:3;border.color:"#58d8ff";border.width:1
                    gradient:Gradient{GradientStop{position:0;color:minMouse.containsMouse?"#37bdeb":"#177da8"}GradientStop{position:1;color:"#0a4163"}}
                    Rectangle{anchors.centerIn:parent;width:12;height:2;radius:1;color:"#e4f6ff"}
                    MouseArea{id:minMouse;anchors.fill:parent;enabled:!hud.locked;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:hud.toggleHidden()}
                    ToolTip.visible:minMouse.containsMouse && !hud.locked;ToolTip.text:"隐藏 HUD（F5 恢复，战斗继续）"
                }
                Rectangle {
                    id: closeButton;objectName:"closeHudButton";visible:!hud.locked
                    x:parent.width-36;y:17;width:22;height:24;radius:3;border.color:"#58d8ff";border.width:1
                    gradient:Gradient{GradientStop{position:0;color:closeMouse.containsMouse?"#37bdeb":"#177da8"}GradientStop{position:1;color:"#0a4163"}}
                    Canvas{anchors.centerIn:parent;width:13;height:13;onPaint:{let c=getContext("2d");c.reset();c.strokeStyle="#e4f6ff";c.lineWidth=2;c.beginPath();c.moveTo(2,2);c.lineTo(11,11);c.moveTo(11,2);c.lineTo(2,11);c.stroke()}}
                    MouseArea{id:closeMouse;anchors.fill:parent;enabled:!hud.locked;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:hud.closeHud()}
                    ToolTip.visible:closeMouse.containsMouse && !hud.locked;ToolTip.text:"停止任务（与 F10 相同）"
                }
                Item {
                    id:lockLabel;objectName:"lockHudButton";anchors.right:parent.right;anchors.rightMargin:10;y:43;width:86;height:24
                    // In locked mode the independently positioned small button
                    // draws the same control above the fully click-through HUD.
                    opacity:hud.locked?0:1
                    Row {anchors.centerIn:parent;spacing:4
                        Canvas {width:13;height:14
                            onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#8b9eaf";c.strokeStyle=c.fillStyle;c.lineWidth=2;
                                c.fillRect(1,6,11,7);c.beginPath();c.arc(9,5,3,Math.PI,0);c.stroke()}}
                        Txt {height:14;text:"F6 锁定";font.pixelSize:12;color:root.unknown}
                    }
                    MouseArea{anchors.fill:parent;enabled:!hud.locked;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:hud.toggleLock()}
                }
                Canvas{x:14;anchors.bottom:parent.bottom;width:parent.width-28;height:2;onWidthChanged:requestPaint();onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#21cdff";c.fillRect(0,0,6,2);c.fillRect(width-10,0,10,2);let g=c.createLinearGradient(0,0,width,0);g.addColorStop(0,"#42ccff");g.addColorStop(.8,"#142948");g.addColorStop(1,"#21cdff");c.fillStyle=g;c.fillRect(10,0,width-24,1)}}
            }
            Column {
                id:content;width:parent.width-28;x:14;spacing:7
                Item {width:1;height:4}
                Rectangle {
                    visible:!hud.locked;width:parent.width;height:30;radius:5;color:"#af102b47";border.color:"#4269d8ff"
                    Txt {x:8;width:32;height:parent.height;text:"✥";font.pixelSize:22;color:root.cyan;horizontalAlignment:Text.AlignHCenter}
                    MouseArea {x:0;width:39;height:parent.height;enabled:!hud.locked;cursorShape:Qt.SizeAllCursor;onPressed:hud.beginDrag();onPositionChanged:if(pressed)hud.drag();onReleased:hud.endDrag();onCanceled:hud.endDrag()}
                    Rectangle {x:38;y:5;width:1;height:20;color:"#4269d8ff"}
                    Txt {x:45;height:parent.height;text:"透明度";font.pixelSize:12;color:"#a1c9e1"}
                    Slider {
                        id:opacityCtl;objectName:"opacitySlider";x:83;y:0;width:89;height:30;from:10;to:100;stepSize:1;value:hud.opacityPercent
                        onMoved:hud.setOpacity(Math.round(value))
                        background:Rectangle {x:opacityCtl.leftPadding;y:opacityCtl.topPadding+opacityCtl.availableHeight/2-height/2;width:opacityCtl.availableWidth;height:6;radius:3;color:"#3c5068";Rectangle{width:opacityCtl.visualPosition*parent.width;height:parent.height;radius:3;color:root.cyan}}
                        handle:Rectangle {x:opacityCtl.leftPadding+opacityCtl.visualPosition*(opacityCtl.availableWidth-width);y:opacityCtl.topPadding+opacityCtl.availableHeight/2-height/2;width:14;height:14;radius:7;color:root.cyan}
                    }
                    Txt {x:174;width:38;height:parent.height;text:hud.opacityPercent+"%";font.pixelSize:12;horizontalAlignment:Text.AlignHCenter}
                    Rectangle {x:216;y:5;width:1;height:20;color:"#4269d8ff"}
                    Txt {x:222;height:parent.height;text:"缩放";font.pixelSize:12;color:"#a1c9e1"}
                    Slider {
                        id:scaleCtl;objectName:"scaleSlider";x:253;y:0;width:92;height:30;from:60;to:100;stepSize:1;value:hud.scalePercent
                        onMoved:if(!pressed)hud.setScalePercent(Math.round(value))
                        onPressedChanged:if(!pressed)hud.setScalePercent(Math.round(value))
                        background:Rectangle {x:scaleCtl.leftPadding;y:scaleCtl.topPadding+scaleCtl.availableHeight/2-height/2;width:scaleCtl.availableWidth;height:6;radius:3;color:"#3c5068";Rectangle{width:scaleCtl.visualPosition*parent.width;height:parent.height;radius:3;color:root.cyan}}
                        handle:Rectangle {x:scaleCtl.leftPadding+scaleCtl.visualPosition*(scaleCtl.availableWidth-width);y:scaleCtl.topPadding+scaleCtl.availableHeight/2-height/2;width:14;height:14;radius:7;color:root.cyan}
                    }
                    Txt {x:346;width:45;height:parent.height;text:Math.round(scaleCtl.value)+"%";font.pixelSize:12;horizontalAlignment:Text.AlignHCenter}
                }
                Repeater {
                    model:2
                    delegate:Rectangle {
                        id:qrow; required property int index
                        property var slot:(root.d.qte||[])[index]||({})
                        width:content.width;height:index===0?69:66;radius:6
                        gradient:Gradient{orientation:Gradient.Horizontal;GradientStop{position:0;color:qrow.slot.hit===undefined||qrow.slot.hit===null?"#47536883":"#73308fbe"}GradientStop{position:1;color:"#4d318eba"}}
                        Rectangle{width:parent.width-2;x:1;y:1;height:1;color:"#2666d9ff"}
                        Rectangle{x:0;y:10;width:3;height:parent.height-20;radius:2;color:root.cyan}
                        Txt{x:12;y:3;width:112;height:36;text:root.roleName(qrow.slot);color:root.cyan;font.pixelSize:16;font.italic:root.roleName(qrow.slot)!=="未知";lineHeight:.9}
                        NumberText{x:124;y:3;width:76;height:36;text:root.num(qrow.slot.score,3);font.pixelSize:25}
                        Txt{x:202;y:3;width:33;height:36;text:"阈值";color:"#b1d5e9";font.pixelSize:16}
                        NumberText{x:237;y:3;width:72;height:36;text:root.num(qrow.slot.threshold,3);font.pixelSize:25}
                        Item {anchors.right:parent.right;anchors.rightMargin:11;y:9;width:72;height:27
                            Canvas{objectName:"qteStatusBackground";anchors.fill:parent;visible:qrow.slot.hit===true;property bool on:qrow.slot.hit===true;onOnChanged:requestPaint()
                                onPaint:{let c=getContext("2d");c.reset();
                                    function path(y,h){c.beginPath();c.moveTo(6,y);c.lineTo(width-1,y);c.lineTo(width-6,y+h);c.lineTo(1,y+h);c.closePath()}
                                    path(2,height-2);c.fillStyle=on?"#da971b":"#081e36";c.fill();path(0,height-3);
                                    let g=c.createLinearGradient(0,0,width,0);g.addColorStop(0,on?"#ffda38":"#a6122e49");g.addColorStop(1,on?"#ffe758":"#cc143653");c.fillStyle=g;c.fill();c.strokeStyle=on?"#ffef8d":"#45c0d8eb";c.lineWidth=1;c.stroke();
                                }}
                            Txt{objectName:"qteStatusText";anchors.centerIn:parent;text:qrow.slot.hit===true ? ((qrow.slot.hold_remaining_ms>0 && (typeof qrow.slot.score!=="number" || qrow.slot.score<qrow.slot.threshold || qrow.slot.consecutive<qrow.slot.required_frames))?"✓ 保持":"✓ 命中"):qrow.slot.hit===false?"− 未命中":"未知";color:qrow.slot.hit===true?"#1d2a3c":root.off;font.pixelSize:qrow.slot.hit===true?14:16;font.italic:true}
                        }
                        Rectangle {x:12;y:47;width:parent.width-24;height:7;radius:2;color:"#081e36"
                            Rectangle{height:parent.height;width:Math.max(0,Math.min(1,qrow.slot.score||0))*parent.width;radius:2;gradient:Gradient{GradientStop{position:0;color:qrow.slot.hit===true?"#ffbb2d":"#779bb8"}GradientStop{position:1;color:qrow.slot.hit===true?"#ffe754":"#bccfdf"}}}
                            Repeater{model:9;Rectangle{required property int index;x:(index+1)*parent.width/10;width:1;height:7;color:"#47061c32"}}
                            Canvas{visible:typeof qrow.slot.threshold==="number";x:(qrow.slot.threshold||0)*parent.width-4;y:-6;width:8;height:17
                                onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#56efff";c.fillRect(3,4,2,13);c.beginPath();c.moveTo(0,0);c.lineTo(8,0);c.lineTo(4,6);c.closePath();c.fill()}}
                        }
                    }
                }
                Row {
                    id:skills;width:parent.width;spacing:8
                    Repeater {
                        model:["ult","weapon","branch"]
                        delegate:Rectangle {
                            id:card;required property string modelData
                            property var v:(root.d.skills||({}))[modelData]||({})
                            property var ready:modelData==="branch"?v.full:v.ready
                            width:(skills.width-16)/3;height:103;radius:7;border.width:1
                            border.color:ready===true?"#99ffde55":"#6b77ccfc"
                            gradient:Gradient{GradientStop{position:0;color:ready===true?"#e025445b":"#e010395a"}GradientStop{position:1;color:ready===true?"#f2112c46":"#ba09233e"}}
                            Canvas{anchors.fill:parent;property color accent:card.ready===true?root.yellow:root.off;onAccentChanged:requestPaint();onWidthChanged:requestPaint()
                                onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#1575dbff";c.beginPath();c.moveTo(width*.75,0);c.lineTo(width*.93,0);c.lineTo(width*.45,height);c.lineTo(width*.28,height);c.closePath();c.fill();c.fillStyle="#0b8adaff";c.beginPath();c.moveTo(width*.97,0);c.lineTo(width,0);c.lineTo(width*.61,height);c.lineTo(width*.56,height);c.closePath();c.fill();
                                    c.fillStyle=accent;c.globalAlpha=.60;c.beginPath();c.moveTo(width-13,1);c.lineTo(width-1,1);c.lineTo(width-1,13);c.closePath();c.fill();}
                            }
                            SkillIcon {anchors.horizontalCenter:parent.horizontalCenter;y:-4;width:70;height:70;assetName:card.modelData==="ult"?(root.d.icon_ultimate||root.d.default_ultimate_asset||"ultimate"):card.modelData;ink:card.ready===true?root.yellow:card.ready===false?root.off:root.unknown}
                            Txt{anchors.horizontalCenter:parent.horizontalCenter;y:58;height:22;text:card.modelData==="ult"?(root.d.ultimate_label||"必杀技"):card.modelData==="weapon"?"武器技":"分支";font.pixelSize:16}
                            Row{anchors.horizontalCenter:parent.horizontalCenter;y:78;spacing:4
                                Txt{height:18;text:card.ready===true?(card.modelData==="branch"?(root.d.branch_ready_label||"就绪"):"就绪"):card.ready===false?(card.modelData==="branch"?(root.d.branch_not_ready_label||"未就绪"):"未就绪"):"未知";color:card.ready===true?root.yellow:root.off;font.pixelSize:13}
                                NumberText{height:18;visible:!!card.v && typeof card.v.cooldown==="number";text:root.num(card.v && card.v.cooldown,1)+" s";color:root.off;font.pixelSize:15}
                            }
                            Rectangle{visible:!!card.v && typeof card.v.progress==="number";x:9;anchors.bottom:parent.bottom;anchors.bottomMargin:5;width:parent.width-18;height:3;color:"#061a30";Rectangle{width:Math.max(0,Math.min(1,card.v.progress||0))*parent.width;height:parent.height;color:root.cyan}}
                        }
                    }
                }
                Column {
                    width:parent.width;spacing:1
                    Rectangle {
                        width:parent.width;height:37;radius:5;color:"#9e092444"
                        SkillIcon{x:11;y:7;width:22;height:22;assetName:"ring";ink:root.cyan}
                        Txt{x:40;height:parent.height;text:"星之环";color:root.cyan;font.pixelSize:15}
                        Row{anchors.right:parent.right;anchors.rightMargin:11;height:parent.height;spacing:8
                            Txt{height:parent.height;visible:root.d.ring ? (root.d.ring.active===true&&root.d.ring.estimated===true) : false;text:"估算";font.pixelSize:12;color:"#b1d5e9"}
                            NumberText{height:parent.height;visible:root.d.ring ? root.d.ring.active===true : false;text:root.num(root.d.ring?root.d.ring.remaining:null,1)+" s";font.pixelSize:19}
                            Txt{height:parent.height;text:root.d.ring&&root.d.ring.active===true?("│ "+(root.d.ring.finishable?"可收尾":"保护中")):root.d.ring&&root.d.ring.active===false?"未开启":"未知";font.pixelSize:14}
                        }
                    }
                    Repeater {
                        model:root.d.buffs||[]
                        delegate:Rectangle {
                            id:buff;required property var modelData
                            width:content.width;height:30;color:"#9e092444";radius:3
                            Canvas{x:12;y:7;width:18;height:18;onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#19d8ff";for(let y=1;y<=8;y+=7){c.beginPath();c.moveTo(0,y+5);c.lineTo(9,y);c.lineTo(18,y+5);c.lineTo(18,y+10);c.lineTo(9,y+5);c.lineTo(0,y+10);c.closePath();c.fill()}}}
                            Txt{x:40;width:220;height:parent.height;elide:Text.ElideRight;text:buff.modelData.name||"增益";color:root.cyan;font.pixelSize:14}
                            Row{anchors.right:parent.right;anchors.rightMargin:11;height:parent.height;spacing:7
                                Txt{height:parent.height;visible:typeof buff.modelData.remaining==="number"&&buff.modelData.estimated;text:"估算";font.pixelSize:12;color:"#b1d5e9"}
                                NumberText{height:parent.height;visible:typeof buff.modelData.remaining==="number";text:root.num(buff.modelData.remaining,1)+" s";font.pixelSize:19}
                                Txt{height:parent.height;visible:typeof buff.modelData.remaining!=="number";text:"未知";font.pixelSize:14}
                            }
                        }
                    }
                }
                Item {width:parent.width;height:12
                    Rectangle{x:0;y:6;width:parent.width/2-10;height:1;color:"#438ac6dc"}
                    Txt{anchors.centerIn:parent;text:"✦";color:"#43c9f4";font.pixelSize:12}
                    Rectangle{anchors.right:parent.right;y:6;width:parent.width/2-10;height:1;color:"#438ac6dc"}
                }
                Rectangle {
                    id:axis;width:parent.width;height:!hud.locked&&root.selected>=0?92:58;radius:5;color:"#9e092444";border.color:"#4269d8ff"
                    property var spans:root.tl.spans||[]
                    property real total:Math.max(1,root.tl.total_ms||0)
                    property var chosen:root.selected>=0&&root.selected<spans.length?spans[root.selected]:null
                    Txt{id:stepTitle;objectName:"timelineStepText";x:10;y:5;height:20
                        width:Math.max(0,(delayBadge.visible?delayBadge.x:timeLabels.x)-x-5)
                        text:root.tl.step_ref||root.tl.action||"等待动作"
                        font.family:root.tl.action?"Arial":"Microsoft YaHei UI";color:root.cyan;font.pixelSize:14
                        fontSizeMode:Text.HorizontalFit;minimumPixelSize:9;elide:Text.ElideRight
                        MouseArea{id:titleMouse;anchors.fill:parent;hoverEnabled:!hud.locked;acceptedButtons:Qt.NoButton}
                        ToolTip.visible:titleMouse.containsMouse && !hud.locked && !!root.tl.step_ref
                        ToolTip.text:stepTitle.text;ToolTip.delay:350
                    }
                    Row{id:timeLabels;anchors.right:parent.right;anchors.rightMargin:9;y:5;height:20;spacing:4;NumberText{height:20;text:root.tl.action?root.num(hud.elapsed/1000,2):"—";color:root.yellow;font.pixelSize:14}NumberText{height:20;visible:!!root.tl.action;text:"/ "+root.num((root.tl.total_ms||0)/1000,2)+" s";color:root.whiteInk;font.pixelSize:14}}
                    Txt{id:delayBadge;visible:root.tl.overrun_ms>50;anchors.right:timeLabels.left;anchors.rightMargin:4;y:5;height:20;text:"延迟";color:root.yellow;font.pixelSize:11}
                    Rectangle {
                        id:rail;objectName:"timelineRail";x:10;width:parent.width-20;height:14;y:axis.chosen&&!hud.locked?48:32;radius:3;color:"#061a30";border.color:"#4069d8ff"
                        Repeater {
                            model:axis.spans
                            delegate:Rectangle {
                                id:block;required property var modelData;required property int index
                                property bool selectedBlock:!hud.locked&&((axis.chosen&&root.selected===index)||mouse.containsMouse)
                                x:modelData.start_ms/axis.total*rail.width
                                width:modelData.kind==="tap"?Math.min(3,rail.width-x):Math.max(0,(modelData.end_ms-modelData.start_ms)/axis.total*rail.width)
                                height:selectedBlock?19:14;y:(rail.height-height)/2;radius:1
                                border.width:modelData.kind==="wait"?0:1;border.color:"#c3efff"
                                color:modelData.kind==="wait"?(selectedBlock?"#35516e":"#142d46"):(selectedBlock?"#effdff":"#58d9f7")
                                z:selectedBlock?3:modelData.kind==="tap"?2:1
                                MouseArea{id:mouse;hoverEnabled:!hud.locked;enabled:!hud.locked;x:Math.min(0,(parent.width-8)/2);width:Math.max(parent.width,8);height:24;anchors.verticalCenter:parent.verticalCenter;cursorShape:Qt.PointingHandCursor;onClicked:root.selected=index}
                            }
                        }
                        Rectangle{x:Math.max(0,Math.min(rail.width-2,hud.elapsed/axis.total*rail.width));y:-4;width:2;height:22;z:5;visible:!!root.tl.action;color:root.yellow}
                        NumberText {
                            id:above;visible:axis.chosen!==null&&!hud.locked
                            x:axis.chosen?Math.max(0,Math.min(rail.width-width,(axis.chosen.start_ms+axis.chosen.end_ms)/2/axis.total*rail.width-width/2)):0
                            y:-20;z:7;font.pixelSize:12
                            text:!axis.chosen?"":axis.chosen.kind==="tap"?(axis.chosen.key+" · 点按未测"):axis.chosen.kind==="wait"?root.sec(axis.chosen.end_ms-axis.chosen.start_ms):axis.chosen.key+" · "+root.sec(axis.chosen.end_ms-axis.chosen.start_ms)
                        }
                        NumberText{id:leftNote;visible:above.visible;x:axis.chosen?Math.max(0,Math.min(rail.width-width,axis.chosen.start_ms/axis.total*rail.width-width/2)):0;y:19;font.pixelSize:11;z:7;text:axis.chosen?root.sec(axis.chosen.start_ms):""}
                        NumberText{visible:above.visible && axis.chosen && axis.chosen.kind!=="tap";x:axis.chosen?Math.max(0,Math.min(rail.width-width,axis.chosen.end_ms/axis.total*rail.width-width/2)):0;y:19;font.pixelSize:11;z:7;text:axis.chosen?root.sec(axis.chosen.end_ms):""}
                    }
                }
                Row {width:parent.width;height:33;spacing:8
                    Txt{height:parent.height;text:"►";color:root.cyan;font.pixelSize:20}
                    Txt{height:parent.height;text:"执行中";color:root.cyan;font.pixelSize:15}
                    Txt{objectName:"executingActionText";height:parent.height;width:parent.width-104;text:root.tl.action||root.d.action||"未知";font.family:(root.tl.action||root.d.action)?"Arial":"Microsoft YaHei UI";font.pixelSize:14;elide:Text.ElideRight}
                }
                Rectangle {width:parent.width;height:42;radius:6;color:"#d28f17"
                    Rectangle{x:0;y:0;width:parent.width;height:39;radius:6;border.color:"#fff1a7";border.width:1;gradient:Gradient{orientation:Gradient.Horizontal;GradientStop{position:0;color:"#ffda38"}GradientStop{position:1;color:"#ffe758"}}}
                    Canvas{anchors.right:parent.right;width:30;height:39;onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#66ffffff";for(let x=9;x<=20;x+=9){c.beginPath();c.moveTo(x,0);c.lineTo(x+6,0);c.lineTo(x-7,39);c.lineTo(x-13,39);c.closePath();c.fill()}}}
                    Txt{x:10;height:39;text:"» 下一步";color:"#1c2c41";font.pixelSize:15;font.weight:Font.Black}
                    Txt{x:87;width:parent.width-98;height:39;text:root.d.decision||"未知";color:"#1c2c41";font.pixelSize:14;elide:Text.ElideRight}
                }
                Item {width:1;height:7}
            }
        }
    }
    Rectangle { visible:!surface.scalePreviewing; anchors.fill:frame; radius:14; color:"transparent"; border.width:2; border.color:"#d3f4ff"; z:10; enabled:false }

}
    Rectangle {
        id: resizeOutline
        objectName: "scalePreviewOutline"
        visible: surface.scalePreviewing
        x: 0; y: 0
        width: surface.previewWidth
        height: surface.previewHeight
        radius: 17*surface.previewPercent/100
        color: "transparent"
        border.color: "#19d8ff"; border.width: 2
        enabled: false; z: 100
        Rectangle {
            anchors.fill: parent; anchors.margins: 3
            radius: Math.max(0,parent.radius-3); color: "transparent"
            border.color: "#d3f4ff"; border.width: 1
        }
    }
}
