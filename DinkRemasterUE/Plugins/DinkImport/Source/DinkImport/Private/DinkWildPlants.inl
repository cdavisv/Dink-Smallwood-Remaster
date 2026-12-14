// Included by DinkGreyboxAssets.cpp. Build the small plants once during import, in centimetres.
// Lit, two-sided faces carry the colour gradients, so the silhouettes hold up in close views.
class FWildPlant
{
	FMeshWriter& Mesh;
	const FPolygonGroupID Group;
	TVertexInstanceAttributesRef<FVector4f> Colors;
	FRandomStream Random;
	using V = FVector3f;
	const V Up = V::UpVector;

	static V Ray(float Angle) { return V(FMath::Cos(Angle), FMath::Sin(Angle), 0); }

	// Share vertices along a ribbon or around a stalk so the normals run continuously.
	struct FPoint { V Position, Color; };
	void Strip(int32 Rows, int32 Cols, bool bWrap, TFunctionRef<FPoint(float, float)> Sample)
	{
		TArray<FVertexInstanceID, TInlineAllocator<48>> Corners;
		const int32 Sides = bWrap ? Cols : Cols - 1;
		for (int32 Y = 0; Y < Rows; ++Y)
			for (int32 X = 0; X < Cols; ++X)
			{
				const float U = float(X) / Sides, T = float(Y) / (Rows - 1);
				const FPoint P = Sample(U, T);
				const FVertexID Vertex = Mesh.Desc.CreateVertex();
				Mesh.Positions[Vertex] = P.Position;
				const FVertexInstanceID Corner = Mesh.Desc.CreateVertexInstance(Vertex);
				Mesh.UVs.Set(Corner, 0, FVector2f(U, T));
				// StaticMeshBuilder encodes the source as sRGB bytes. The vertex colour
				// pin reads those bytes directly, so encode the desired linear albedo here.
				const FColor Albedo = FLinearColor(P.Color).ToFColor(false);
				Colors[Corner] = FVector4f(FLinearColor::FromSRGBColor(Albedo));
				Corners.Add(Corner);
			}
		for (int32 Y = 0; Y + 1 < Rows; ++Y)
			for (int32 X = 0; X < Sides; ++X)
			{
				const int32 A = Y * Cols + X, B = Y * Cols + (X + 1) % Cols;
				Mesh.Desc.CreateTriangle(Group, {Corners[A], Corners[B + Cols], Corners[B]});
				Mesh.Desc.CreateTriangle(Group, {Corners[A], Corners[A + Cols], Corners[B + Cols]});
				Mesh.Triangles += 2;
			}
	}

	void Stalk(V Base, V Axis, float Width)
	{
		Strip(2, 5, true, [&](float U, float T) -> FPoint
		{
			return {Base + Axis * T + Ray(U * UE_TWO_PI) * (Width * (1.f - .6f * T)),
				FMath::Lerp(V(.035f, .052f, .009f), V(.27f, .33f, .06f), T)};
		});
	}

	void Cattails()
	{
		// Cinnamon seed heads with a narrow spike above, surrounded by long folded strap leaves.
		for (int32 I = 0; I < 3; ++I)
		{
			const V Dir = Ray(2.4f * I);
			const V Base = Dir * (8.f + 2.f * I) - Up * 4.f;
			const V Axis = Dir * Random.FRandRange(6.f, 22.f) + Up * (138.f - I * 16.f);
			Stalk(Base, Axis, .83f);
			Strip(6, 8, true, [&](float U, float T) -> FPoint
			{
				const V Centre = Base + Axis * (.745f + T * .195f);
				const float Radius = FMath::Min(1.f, .08f + 6.f * FMath::Min(T, 1.f - T)) * (2.15f - .45f * T);
				return {Centre + Ray(U * UE_TWO_PI) * Radius,
					FMath::Lerp(V(.061f, .021f, .008f), V(.23f, .085f, .022f), T) * Random.FRandRange(.74f, 1.16f)};
			});
		}
		for (int32 I = 0; I < 23; ++I)
		{
			const float Angle = I * 2.4f;
			const V Dir = Ray(Angle);
			const float Length = Random.FRandRange(58.f, 120.f);
			const float Arch = Random.FRandRange(.05f, .66f);
			const float Spread = Random.FRandRange(17.f, 39.f);
			const V Tip = FMath::Lerp(V(.13f, .24f, .044f), V(.46f, .34f, .075f), Random.FRand() * .8f);
			Strip(6, 3, false, [&](float U, float T) -> FPoint
			{
				const float Side = 2.f * U - 1.f;
				const V Centre = Dir * (12.f + Spread * T * (.24f + T)) + Up * (Length * T * (1.f - Arch * T * T) - 4.f);
				const V Fold = Ray(Angle + 1.57f + T * .7f) * (1.75f * Side) + Dir * (.56f * FMath::Abs(Side));
				return {Centre + Fold * (1.f - .98f * T * T),
					FMath::Lerp(V(.025f, .043f, .012f), Tip, T) * (.83f + .17f * Side)};
			});
		}
	}

	void Lupines()
	{
		for (int32 I = 0; I < 3; ++I)
		{
			const V Dir = Ray(2.4f * I);
			const V Base = Dir * (6.f + I * 3.f) - Up * 3.f;
			const V Axis = Dir * (5.f + I * 4.f) + Up * (79.f - I * 9.f);
			Stalk(Base, Axis, .53f);
			// Spirals of little cupped petals, wider at the bottom. Young buds at the crown are pale.
			const V Violet = I == 1 ? V(.27f, .062f, .42f) : V(.115f, .084f, .49f);
			for (int32 J = 0; J < 36; ++J)
			{
				const float Age = J / 35.f, A = 2.4f * J;
				const V Root = Base + Axis * (.62f + Age * .38f);
				const V Face = Ray(A), Side = Ray(A + 1.57f);
				const float Size = (1.f - .78f * Age * Age) * Random.FRandRange(.85f, 1.2f);
				Strip(3, 3, false, [&](float U, float T) -> FPoint
				{
					const float W = 2.f * U - 1.f;
					const V Petal = Face * (3.9f * T - 1.8f * T * T) + Up * (T * (T * 3.6f - W * W) - .25f)
						+ Side * (W * (.2f + 1.6f * FMath::Sin(2.55f * T)));
					return {Root + Petal * Size, FMath::Lerp(Violet * (.45f + .65f * T), V(.79f, .66f, .95f),
						.64f * Age * Age + .33f * T * (1.f - W * W))};
				});
			}
			for (int32 J = 0; J < 12; ++J)
			{
				const V Root = Base + Axis * (.16f + .033f * J);
				const V Face = Ray(2.4f * J), Side = Ray(2.4f * J + 1.57f);
				Strip(4, 2, false, [&](float U, float T) -> FPoint
				{
					return {Root + Face * (T * 13.f) + Up * (13.f * T - 10.f * T * T)
						+ Side * ((2.f * U - 1.f) * (.08f + 1.85f * FMath::Sin(UE_PI * T))),
						FMath::Lerp(V(.02f, .04f, .007f), V(.093f, .23f, .045f), T)};
				});
			}
		}
	}

	void Bracken()
	{
		// Low fronds spread out from the crown, the younger ones turn upwards.
		// Alternate the leaflets along the rib, reducing their span towards the tip.
		for (int32 I = 0; I < 7; ++I)
		{
			const float Angle = 2.4f * I + Random.FRandRange(-.22f, .22f);
			const V Face = Ray(Angle), Side = Ray(Angle + 1.57f);
			const float Span = (I < 4 ? 59.f : 36.f) * Random.FRandRange(.85f, 1.18f);
			const float Rise = (I < 4 ? 71.f : 96.f) * Random.FRandRange(.94f, 1.12f);
			const float Twist = Random.FRandRange(-.55f, .55f);
			auto Arch = [&](float T)
			{
				return Face * (Span * T * (.48f + .52f * T)) + Side * (Twist * Span * T * T * .32f)
					+ Up * (Rise * T - (.14f * Rise + .82f * Span) * T * T * T - 3.f);
			};
			const V Green = FMath::Lerp(V(.018f, .061f, .012f), V(.098f, .18f, .024f), Random.FRand());
			Strip(9, 2, false, [&](float U, float T) -> FPoint
			{
				return {Arch(T) + Side * ((U - .5f) * (.94f - .82f * T)), Green * (.34f + T)};
			});
			for (int32 J = 0; J < 25; ++J)
			{
				const float F = .21f + J * .032f;
				const V Root = Arch(F);
				const V Across = (Side + Up * (Twist * F)) * (J % 2 ? 1.f : -1.f);
				const float Scale = (.17f + .86f * FMath::Sin(UE_PI * F)) * Random.FRandRange(.82f, 1.14f);
				const float Curl = Random.FRandRange(2.6f, 6.2f);
				const float Tilt = Random.FRandRange(-.55f, .55f);
				const V Along = (Arch(F + .01f) - Root).GetSafeNormal();
				Strip(4, 2, false, [&](float U, float T) -> FPoint
				{
					const float W = (.085f + 1.51f * FMath::Sin(UE_PI * T) * (1.25f - .62f * T)) * (2.f * U - 1.f);
					const V Blade = Across * (12.f * T) + Along * (4.5f * T + 3.f * T * T + W)
						+ Up * (Curl * T - 6.2f * T * T + Tilt * W);
					return {Root + Blade * Scale, Green * (.28f + .36f * F + .59f * T + .18f * U)};
				});
			}
		}
	}

public:
	FWildPlant(FMeshWriter& Writer, int32 Seed)
		: Mesh(Writer), Group(Mesh.Group(TEXT("Plant"))), Colors(Mesh.Attributes.GetVertexInstanceColors()), Random(Seed) {}

	void Grow(FName Name)
	{
		if (Name == TEXT("SM_DinkCattails")) Cattails();
		else if (Name == TEXT("SM_DinkLupines")) Lupines();
		else Bracken();
	}
};
