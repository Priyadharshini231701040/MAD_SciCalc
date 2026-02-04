package com.example.prj3

import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

class MainActivity : AppCompatActivity() {

    private var count = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_main)
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.main)) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        val countTextView = findViewById<TextView>(R.id.countTextView)
        val checkInButton = findViewById<Button>(R.id.checkInButton)
        val checkOutButton = findViewById<Button>(R.id.checkOutButton)

        checkInButton.setOnClickListener {
            count++
            countTextView.text = "Count: $count"
        }

        checkOutButton.setOnClickListener {
            if (count > 0) {
                count--
                countTextView.text = "Count: $count"
            }
        }
    }
}