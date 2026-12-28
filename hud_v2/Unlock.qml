import QtQuick
Item {
    id: outer
    objectName:"hudUnlockSurface"
    width: Math.round(86*hud.scalePercent/100)
    height: Math.round(24*hud.scalePercent/100)
    Item {
        width:86;height:24;scale:hud.scalePercent/100;transformOrigin:Item.TopLeft
        Rectangle{anchors.fill:parent;radius:4;color:mouse.containsMouse?"#6049beec":"#15112640"}
        Row {anchors.centerIn:parent;spacing:4
            Canvas{width:13;height:14
                onPaint:{let c=getContext("2d");c.reset();c.fillStyle="#19d8ff";c.strokeStyle="#19d8ff";c.lineWidth=2;
                    c.fillRect(1,6,11,7);c.beginPath();c.arc(6.5,5,3,Math.PI,0);c.stroke();c.beginPath();c.moveTo(3.5,5);c.lineTo(3.5,7);c.stroke()}}
            Text{height:14;verticalAlignment:Text.AlignVCenter;text:"F6 解锁";font.family:"Microsoft YaHei UI";font.pixelSize:12;font.bold:true;color:"#19d8ff"}
        }
        MouseArea{id:mouse;objectName:"unlockMouseArea";anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:hud.toggleLock()}
    }
}
