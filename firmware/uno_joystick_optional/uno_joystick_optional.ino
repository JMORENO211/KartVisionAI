// Optional only if the existing UNO sketch does not produce x,y,button CSV.
// Keep your original UNO sketch saved separately.
void setup() {
  pinMode(2, INPUT_PULLUP);
  Serial.begin(115200);
}
void loop() {
  Serial.print(analogRead(A0));
  Serial.print(',');
  Serial.print(analogRead(A1));
  Serial.print(',');
  Serial.println(digitalRead(2)); // 0 = pressed
  delay(10);
}
