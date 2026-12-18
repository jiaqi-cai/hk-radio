package dev.jiaqi.hkradio

import android.app.Application

class HKRadioApp : Application() {
    override fun onCreate() {
        super.onCreate()
        CaptionManager.init(this)
    }
}
