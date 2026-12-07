# kotlinx.serialization keeps generated serializers via its bundled rules.
# Media3 ships consumer rules.

# ML Kit discovers its ComponentRegistrars reflectively (MlKitInitProvider); R8 must keep their no-arg constructors.
-keep class com.google.mlkit.**.*Registrar { <init>(); }
-keep class * implements com.google.firebase.components.ComponentRegistrar { <init>(); }
