import { createCipheriv, createDecipheriv, randomBytes } from 'crypto';
import { config } from '../config/config';

const ALGORITHM = 'aes-256-cbc';
const KEY_BYTE_LENGTH = 32;
const IV_BYTE_LENGTH = 16;

function getKey(): Buffer {
  const key = Buffer.from(config.bankingEncryptionKey, 'hex');
  if (key.length !== KEY_BYTE_LENGTH) {
    throw new Error(
      `BANKING_ENCRYPTION_KEY must be a ${KEY_BYTE_LENGTH * 2}-character hex string (${KEY_BYTE_LENGTH} bytes)`,
    );
  }
  return key;
}

export function encrypt(text: string): string {
  const iv = randomBytes(IV_BYTE_LENGTH);
  const key = getKey();
  const cipher = createCipheriv(ALGORITHM, key, iv);
  let encrypted = cipher.update(text, 'utf8', 'hex');
  encrypted += cipher.final('hex');
  return `${iv.toString('hex')}:${encrypted}`;
}

export function decrypt(encryptedData: string): string {
  const colonIndex = encryptedData.indexOf(':');
  if (colonIndex === -1) {
    throw new Error('Invalid encrypted data format: missing IV separator');
  }
  const ivHex = encryptedData.slice(0, colonIndex);
  const encryptedHex = encryptedData.slice(colonIndex + 1);
  if (!ivHex || !encryptedHex) {
    throw new Error('Invalid encrypted data format: empty IV or ciphertext');
  }
  const iv = Buffer.from(ivHex, 'hex');
  const key = getKey();
  const decipher = createDecipheriv(ALGORITHM, key, iv);
  let decrypted = decipher.update(encryptedHex, 'hex', 'utf8');
  decrypted += decipher.final('utf8');
  return decrypted;
}
