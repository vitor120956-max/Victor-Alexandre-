package com.vitoralexandre.jarvis;

import android.service.voice.VoiceInteractionSession;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;

/** Minimal session implementation so Android can offer JARVIS as a digital assistant. */
public final class JarvisVoiceInteractionSession extends VoiceInteractionSession {
    private final Context context;

    public JarvisVoiceInteractionSession(Context context) {
        super(context);
        this.context = context;
    }

    @Override
    public void onShow(Bundle args, int showFlags) {
        super.onShow(args, showFlags);
        Intent intent = new Intent(context, MainActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        context.startActivity(intent);
    }
}
