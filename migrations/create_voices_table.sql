-- Migration: Create voices table for voice library
-- This table stores voice metadata from Cartesia and ElevenLabs

CREATE TABLE IF NOT EXISTS voices (
    -- Primary key is our internal UUID
    voice_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- External provider voice ID (the ID from Cartesia or ElevenLabs)
    external_id VARCHAR(255) NOT NULL,
    
    -- Voice source/provider
    source VARCHAR(20) NOT NULL CHECK (source IN ('cartesia', 'elevenlabs')),
    
    -- Basic voice metadata
    name VARCHAR(255) NOT NULL,
    description TEXT,
    
    -- Preview audio URL
    preview_url TEXT,
    
    -- Language code (e.g., 'en', 'es', 'fr')
    language VARCHAR(10),
    
    -- Gender presentation (masculine, feminine, gender_neutral, or from labels)
    gender VARCHAR(50),
    
    -- Additional labels/tags stored as JSONB (useful for ElevenLabs labels)
    labels JSONB DEFAULT '{}',
    
    -- Whether this voice is available for use
    is_active BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Ensure unique external_id per source
    UNIQUE(external_id, source)
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_voices_source ON voices(source);
CREATE INDEX IF NOT EXISTS idx_voices_language ON voices(language);
CREATE INDEX IF NOT EXISTS idx_voices_is_active ON voices(is_active);
CREATE INDEX IF NOT EXISTS idx_voices_external_id ON voices(external_id);

-- Enable Row Level Security
ALTER TABLE voices ENABLE ROW LEVEL SECURITY;

-- Policy: All authenticated users can read voices
CREATE POLICY "Anyone can read voices" ON voices
    FOR SELECT
    USING (true);

-- Policy: Only admins can insert/update/delete (via service role)
-- This assumes voice management is done via admin scripts, not user actions

-- Add comment for documentation
COMMENT ON TABLE voices IS 'Voice library storing metadata from Cartesia and ElevenLabs TTS providers';
COMMENT ON COLUMN voices.external_id IS 'The voice ID from the external provider (Cartesia or ElevenLabs)';
COMMENT ON COLUMN voices.source IS 'Voice provider: cartesia or elevenlabs';
COMMENT ON COLUMN voices.labels IS 'Additional metadata/tags as JSON (e.g., ElevenLabs labels)';

