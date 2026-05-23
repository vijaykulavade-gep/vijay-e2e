import { encrypt, decrypt } from '../../../src/utils/encryption';

describe('encryption', () => {
  describe('encrypt / decrypt roundtrip', () => {
    it('decrypts to the original plaintext', () => {
      const plaintext = 'account-123456789';
      const ciphertext = encrypt(plaintext);
      expect(decrypt(ciphertext)).toBe(plaintext);
    });

    it('produces a different ciphertext each call (random IV)', () => {
      const c1 = encrypt('same-value');
      const c2 = encrypt('same-value');
      expect(c1).not.toBe(c2);
    });

    it('stores ciphertext in iv_hex:data_hex format', () => {
      const ciphertext = encrypt('hello');
      const parts = ciphertext.split(':');
      expect(parts).toHaveLength(2);
      expect(parts[0]).toMatch(/^[0-9a-f]{32}$/); // 16-byte IV → 32 hex chars
      expect(parts[1]).toMatch(/^[0-9a-f]+$/);
    });

    it('handles empty string input', () => {
      expect(decrypt(encrypt(''))).toBe('');
    });

    it('handles unicode input', () => {
      const text = 'Ünïcödé ← banköverföring';
      expect(decrypt(encrypt(text))).toBe(text);
    });
  });

  describe('decrypt error paths', () => {
    it('throws when colon separator is missing', () => {
      expect(() => decrypt('nocolon')).toThrow('Invalid encrypted data format: missing IV separator');
    });

    it('throws when IV part is empty', () => {
      expect(() => decrypt(':somedata')).toThrow('Invalid encrypted data format: empty IV or ciphertext');
    });

    it('throws when ciphertext part is empty', () => {
      expect(() => decrypt('aabbccdd:')).toThrow('Invalid encrypted data format: empty IV or ciphertext');
    });
  });
});
