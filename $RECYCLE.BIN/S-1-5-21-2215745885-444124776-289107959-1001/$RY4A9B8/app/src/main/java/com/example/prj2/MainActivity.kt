package com.example.prj2

import android.graphics.Color
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import com.example.prj2.R

class MainActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_main)

        val textView = findViewById<TextView>(R.id.text)
        val changeFont = findViewById<Button>(R.id.changefont)
        val changeColor = findViewById<Button>(R.id.changecolor)
        val changeBg = findViewById<Button>(R.id.changebg)
        val layout = findViewById<LinearLayout>(R.id.main)

        var size = 10f
        changeFont.setOnClickListener {
            textView.textSize = size
            size += 10f
        }
        val textColors = arrayOf(Color.RED, Color.BLUE, Color.GREEN, Color.MAGENTA)
        var textColorIndex = 0

        changeColor.setOnClickListener {
            textView.setTextColor(textColors[textColorIndex])
            textColorIndex = (textColorIndex + 1) % textColors.size
        }

        val bgColors = arrayOf(Color.YELLOW, Color.CYAN, Color.LTGRAY, Color.WHITE)
        var bgIndex = 0

        changeBg.setOnClickListener {
            layout.setBackgroundColor(bgColors[bgIndex])
            bgIndex = (bgIndex + 1) % bgColors.size
        }
    }
}
